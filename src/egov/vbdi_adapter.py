import math
import re
import time
import unicodedata
from urllib.parse import urlsplit

from playwright.sync_api import Error, TimeoutError

from src.core.engine import Paused
from src.core.model import Problem
from .base import Adapter


def norm(text):
    value = unicodedata.normalize("NFD", text.lower().replace("đ", "d"))
    return " ".join(re.sub("[^a-z0-9]+", " ", "".join(
        c for c in value if not unicodedata.combining(c))).split())


class CMUAdapter(Adapter):
    is_paused = staticmethod(lambda: False)

    def select_control(self, key, value):
        """Select2 ẩn thẻ select. Tìm theo nhãn thực tế, tránh đoán thứ tự."""
        label = "Năm" if key == "year" else "Sổ văn bản"
        controls = self.loc(key) if self.s[key] else self.loc("selects")
        end = time.monotonic() + self.cfg["ui_timeout_ms"]/1000
        while True:
            self.auth()
            options = controls.evaluate_all("""els => els.map(el => ({
                name: el.closest('.form-group')?.querySelector('label')?.textContent
                     || el.getAttribute('aria-label') || el.title || el.id || '',
                choices: Array.from(el.options, o => o.label)
            }))""")
            picks = []
            for i, info in enumerate(options):
                title = norm(info["name"])
                labels = [norm(x) for x in info["choices"]]
                if self.s[key]:
                    priority = 5
                elif key == "year":
                    priority = 3 if re.search(r'\bnam\b', title) else (
                        1 if sum(bool(re.fullmatch(r"(nam )?(19|20)\d\d", x)) for x in labels) >= 2 else 0)
                else:
                    priority = 3 if re.search(r"\bso (van ban|vb|di|cong van|dang ky)\b", title) else 0
                if not priority:
                    continue
                for index, choice in enumerate(labels):
                    if (norm(value) == choice or (key == "year" and choice == "nam "+value)
                            or (key == "book" and norm(value) == "tat ca"
                                and choice in ("tat ca so", "tat ca so van ban","tat ca cac so",
                                               "tat ca so van ban di","tat ca cac so van ban di"))):
                        picks.append((priority, i, index))
            if picks:
                rank = max(p[0] for p in picks)
                best = [p for p in picks if p[0] == rank]
                if len(best) != 1:
                    raise Problem(f"Có nhiều lựa chọn {label}. Cần cấu hình selector {key}")
                _, i, index = best[0]
                ctrl = controls.nth(i)
                if ctrl.evaluate("el => el.selectedIndex") != index or ctrl.evaluate("el=>el.selectedOptions.length") != 1:
                    ctrl.select_option(index=index, force=True)
                    self.page.wait_for_timeout(300)
                    self.settled()
                return ctrl, labels[index]
            if time.monotonic() >= end:
                raise Problem(f"Không xác định được {label} hoặc giá trị đã chọn. Kiểm tra cấu hình {key}")
            self.page.wait_for_timeout(150)

    def settled(self):
        self.auth()
        self.loc("loading").first.wait_for(state="hidden")
        self.auth()

    def change(self, button):
        """Chờ bảng kết quả ổn định, không đợi các kết nối nền của eGov."""
        rows = self.loc("rows")
        empty = self.loc("empty").first
        before = rows.first.element_handle() if rows.count() else None
        was_empty = empty.is_visible()
        # Dấu hiệu thay đổi chỉ lưu trong bộ nhớ, không ghi dữ liệu bảng vào log.
        def stamp():
            return rows.evaluate_all("""rows => rows.map(r =>
                [1,2,7,8].map(i=>r.cells[i]?.innerText.trim() || ''))""")

        original = stamp()
        completed = set()
        pending = set()

        def started(req):
            if req.resource_type in ("xhr", "fetch"):
                pending.add(req)

        def finished(req):
            if req in pending:
                pending.discard(req)
                response = req.response()
                if response and response.ok:
                    completed.add(req)

        events = [("request", started), ("requestfinished", finished)]
        for event, handler in events:
            self.page.on(event, handler)
        try:
            button.click()
            start = time.monotonic()
            end = start + self.s.get("result_timeout_ms",60000)/1000
            last, stable, logged = None, start, False
            while time.monotonic() < end:
                if self.is_paused():
                    raise Paused
                self.page.wait_for_timeout(150)
                self.auth()
                now = time.monotonic()
                if not logged and now-start >= 5:
                    self.log("Đang chờ bảng kết quả cập nhật sau khi tra cứu hoặc chuyển trang…")
                    logged = True
                if self.loc("loading").first.is_visible():
                    last = None
                    continue
                values = stamp()
                no_rows = not values and empty.is_visible()
                if not no_rows and (not values or any(not v[0] for v in values)):
                    last = None
                    continue
                state = (values, no_rows)
                if state != last:
                    last, stable = state, now
                    continue
                if now-stable < .5:
                    continue
                replaced = before is not None and not before.evaluate("el => el.isConnected")
                changed = values != original or replaced or no_rows != was_empty
                if changed or (completed and not pending and now-start >= 1):
                    return
            raise Problem("Hết thời gian chờ bảng kết quả cập nhật. Đã dừng để tránh tải kết quả cũ.")
        finally:
            for event, handler in events:
                self.page.remove_listener(event,handler)
            if before is not None:
                before.dispose()

    def search(self, q):
        try:
            self.page.goto(self.s["url"], wait_until="domcontentloaded")
            self.ready("form")
            year = self.select_control("year",str(q.year))
            self.ready("form")
            book = self.select_control("book",q.book)
            values = {"number":q.number, "start":"" if q.number else q.start,
                      "end":"" if q.number else q.end}
            for key, value in values.items():
                self.set_value(key, value)
            for key, value in values.items():
                if self.loc(key).input_value().strip() != value:
                    raise Problem("eGov thay đổi giá trị bộ lọc " + key + ". Đã dừng trước khi tìm kiếm.")
            for ctrl, expected in (year, book):
                actual = ctrl.evaluate("el => el.selectedOptions.length===1 ? el.selectedOptions[0].label : ''")
                if norm(actual) != expected:
                    raise Problem("Năm hoặc Sổ văn bản đã thay đổi. Dừng trước khi tìm kiếm.")
            self.change(self.loc("search"))
            self.current = 1
        except Error:
            self.auth()
            raise

    def check_table(self):
        titles = [norm(x) for x in self.loc("table").locator("thead th").all_inner_texts()]
        expected = {1:"so di", 2:"so ky hieu", 4:"trich yeu", 7:"ngay ban hanh", 8:"phuc dap cho vb"}
        if len(titles) != 10 or any(titles[i] != text for i,text in expected.items()):
            raise Problem("Bảng VB đi không đúng cấu trúc 10 cột. Hãy chụp lại bảng kết quả.")

    def pagination(self, current):
        pager = self.loc("pager")
        count = self.loc("rows").count()
        if not pager.count():
            if count < 20 and current == 1:
                return 1, None
            raise Problem("Không thấy thanh phân trang")
        active = pager.locator(self.s["current"]).first
        if active.count() and active.inner_text().strip().isdigit():
            if int(active.inner_text()) != current:
                raise Problem("Số trang hiển thị không khớp với trang yêu cầu")
        text = pager.inner_text().lower()
        page_pair = re.search(r"\btrang\s*:?\s*(\d+)\s*(?:/|trên)\s*(\d+)", text)
        pages = re.search(r"tổng\s*(?:số\s*)?trang\s*:?\s*(\d+)", text)
        if page_pair and int(page_pair[1]) != current:
            raise Problem("Số trang trong dòng trạng thái không khớp với trang yêu cầu")
        records = re.search(r"(?:tổng(?:\s+số)?(?:\s+(?:văn bản|bản ghi|kết quả))?|trên)\s*:?\s*([\d.,]+)",text)
        total = None
        found = re.search(r"tìm\s+thấy\s+[\d.,]+\s+kết quả\s+trên\s+([\d.,]+)\s+trang",text)
        if found:
            total = int(re.sub(r"\D", "", found[1]))
        elif page_pair:
            total = int(page_pair[2])
        elif pages:
            total = int(pages[1])
        elif records:
            total = math.ceil(int(re.sub(r"\D","",records[1])) / 20)
        buttons = pager.locator(self.s["next"])
        numeric, following = {}, None
        for i, (title, hint) in enumerate(buttons.evaluate_all("""els => els.map(e =>
              [e.innerText.trim(),e.title || e.getAttribute('aria-label') || e.rel || ''])""")):
            if title.isdigit():
                numeric[int(title)] = buttons.nth(i)
            if title in ("›","»",">") or norm(hint or title) in (
                    "next","next page","trang sau","sau","tiep","trang tiep theo"):
                if following is None or title != "»":
                    following = buttons.nth(i)
        nxt = numeric.get(current+1,following)
        if nxt:
            # Một số thanh chỉ hiển thị dải trang lân cận, mở rộng khi duyệt.
            total = max(total or 0,current+1,*numeric)
        elif (total and current < total) or any(i > current for i in numeric):
            raise Problem("Còn trang nhưng không xác định được nút chuyển trang kế tiếp")
        elif total is None and count >= 20 and not active.count() and not numeric:
            raise Problem("Đủ 20 dòng nhưng thiếu thông tin phân trang. Cần đối chiếu thanh trang.")
        return max(current, total or 1), nxt

    def read(self, target):
        try:
            self.auth()
            if not self.loc("rows").count() and self.loc("empty").first.is_visible():
                if target != 1:
                    raise Problem("Trang yêu cầu không tồn tại")
                return [],1
            while True:
                self.check_table()
                total,nxt = self.pagination(self.current)
                if self.current == target:
                    return self.read_rows(), total
                if self.current > target or not nxt:
                    raise Problem("Khoảng trang vượt quá kết quả tra cứu")
                first = self.loc("rows").first
                before = first.inner_text()
                self.change(nxt)
                if first.inner_text() == before:
                    raise Problem("Bảng chưa đổi sau thao tác chuyển trang")
                self.current += 1
        except Error:
            self.auth()
            raise

    def restore_list(self, q, page, rows):
        """Sau lỗi, chỉ tiếp tục nếu khôi phục được đúng danh sách ban đầu."""
        self.auth()
        if (self.loc("table").is_visible() and self.loc("rows").count()
                and not self.loc("detail").is_visible() and not self.loc("preview").is_visible()):
            try:
                self.check_table()
                return
            except Problem:
                pass
        self.log(f"Khôi phục bảng tra cứu • Trang {page}")
        self.search(q)
        restored, _ = self.read(page)
        if q.number:
            restored = [d for d in restored if d.matches(q)]
        if restored != rows:
            raise Paused("Danh sách đã thay đổi sau khi khôi phục. Hãy kiểm tra lại bộ lọc.")
        self.log(f"Đã đối chiếu lại danh sách trang {page}")

    def main_files(self, detail, stage):
        rows = detail.locator(self.s["file_rows"])
        rows.first.wait_for()
        self.settled()
        links = []
        for row in rows.all():
            link = row.locator(self.s["main"])
            if link.count() != 1:
                raise Problem("Thiếu hoặc trùng nút tải tại cột cuối của bảng Văn bản")
            links.append(link)
        if not links:
            raise Problem("Bảng Văn bản không có tệp")
        self.fetch_many(links,stage,"tệp chính")
        if rows.count() != len(links):
            raise Problem("Số tệp chính đã thay đổi trong khi tải")
        return len(links)


class VBDiAdapter(CMUAdapter):
    kind = "vbdi"
    on_guidance = None
    learned_button = None

    def file_button(self,row):
        if self.s["open"]:
            icon = row.locator(self.s["open"])
            if icon.count() == 1 and icon.is_visible():
                return icon
        controls = row.locator(self.s["file_candidates"])
        actions = controls.evaluate_all("""els => els.map(el => {
          const names = e => e ? [e.title,e.getAttribute('aria-label'),e.className,
                         e.getAttribute('ng-click'),e.getAttribute('data-ng-click')].join(' ') : '';
          return names(el)+' '+names(el.querySelector('i'))+' '+names(el.closest('td'));
        })""")
        matches = [i for i, hint in enumerate(actions)
                   if re.search(r"paperclip|dinh\s*kem|attachment|(?:list|show|view|open|get)\s*files?|danh sach (?:tep|file)|tai (?:van ban|file)|fa files o",norm(hint))
                   and not re.search(r"delete|remove|xoa|chuyen xu ly|ky so",norm(hint))]
        if len(matches) == 1:
            return controls.nth(matches[0])
        if self.learned_button:
            selector, icon = self.learned_button
            candidate = row.locator(selector)
            if candidate.count() == 1 and self.icon_signature(candidate) == icon:
                return candidate
        if not self.on_guidance:
            raise Problem("Chưa xác định duy nhất nút mở danh sách tệp")
        return None

    @staticmethod
    def icon_signature(button):
        # Chỉ so khớp lớp biểu tượng giữa các dòng trong cùng lượt tải.
        return button.evaluate("""el => {
            const icon=el.matches('i')?el:el.querySelector('i');
            const classes=Array.from(icon?.classList || []).sort();
            const hints=[el,icon,el.closest('td')].filter(Boolean).map(e=>
                [e.title,e.getAttribute('aria-label'),e.getAttribute('ng-click'),
                 e.getAttribute('data-ng-click'),e.className].join(' ')).join(' ');
            if (/delete|remove|xóa|xoá|xoa|edit|sửa|chuyển|chuyen|ký số|kyso|send|trash/i.test(hints)) return '';
            return classes.join(' ');
        }""")

    def guide(self, row, doc):
        """Chỉ nhận thao tác mở tệp của dòng đang xử lý, không lưu nội dung trang."""
        choices = {"4:i":"td:nth-child(4) > i", "4:td":"td:nth-child(4)",
                   "10:a":"td:nth-child(10) > a", "10:span":"td:nth-child(10) > span"}
        self.page.bring_to_front()
        row.scroll_into_view_if_needed()
        row.evaluate("""row => {
            const note=document.createElement('div');
            note.id='egov-file-help';
            note.textContent='Bấm biểu tượng mở danh sách tệp ở dòng viền xanh. Phần mềm sẽ tự tải.';
            note.style.cssText='position:fixed;bottom:8px;left:50%;transform:translateX(-50%);'+
              'z-index:2147483647;background:#104787;color:white;padding:12px 22px;'+
              'border-radius:8px;font:600 16px Segoe UI;pointer-events:none';
            document.body.append(note);
            const previous=row.style.outline;
            row.style.outline='3px solid #008adc';
            const listener=e=>{
                if(!e.isTrusted) return;
                const cell=e.target.closest('td');
                if(!cell || cell.parentElement!==row) return;
                const col=cell.cellIndex+1;
                const button=e.target.closest('a,span') || e.target.closest('i') || cell;
                if([4,10].includes(col)) note.dataset.choice=col+':'+button.localName;
            };
            document.addEventListener('click',listener,true);
            note.cleanup=()=>{
                document.removeEventListener('click',listener,true);
                row.style.outline=previous;
                note.remove();
            };
        }""")
        try:
            self.log(f"VB đi {doc.number} • Bấm biểu tượng tệp trên dòng viền xanh trong trình duyệt.")
            self.on_guidance("Chờ chọn biểu tượng tệp trong trình duyệt")
            deadline = time.monotonic() + float(self.s.get("assist_seconds",120))
            while not self.loc("detail").is_visible():
                self.auth()
                if self.is_paused():
                    raise Paused
                if self.loc("preview").is_visible():
                    raise Paused("Đã mở xem trước PDF. Bấm Tiếp tục và chọn biểu tượng danh sách tệp.")
                if time.monotonic() >= deadline:
                    raise Paused("Chưa chọn được biểu tượng tệp. Bấm Tiếp tục để thử lại trên dòng này.")
                self.page.wait_for_timeout(150)
            selected = self.page.evaluate("document.getElementById('egov-file-help')?.dataset.choice")
            if selected not in choices:
                raise Paused("Hộp tệp chưa khớp dòng được đánh dấu. Bấm Tiếp tục để thử lại.")
            self.verify_row(row,doc)
            selector = choices[selected]
            target = row.locator(selector)
            if target.count() != 1:
                raise Paused("Không xác định được biểu tượng tệp của dòng hiện tại.")
            signature = self.icon_signature(target)
            if signature:
                self.learned_button = (selector,signature)
                self.log("Đã nhận diện biểu tượng tệp cho các dòng cùng cấu trúc trong lượt tải này.")
        finally:
            try:
                self.page.evaluate("document.getElementById('egov-file-help')?.cleanup?.()")
            except Error:
                pass

    def verify_row(self, row, doc):
        for field in ("number","symbol","issued"):
            if row.locator(self.s["columns"][field]).inner_text().strip() != getattr(doc,field):
                raise Problem("Dòng VB đi đã thay đổi trước khi mở")

    def tab_files(self, tab, doc, stage):
        """Tab do eGov mở từ Trích yếu. Chỉ tải hai nhóm thuộc Thông tin chính."""
        spec = self.s["detail_tab"]
        child = VBDiAdapter(tab, self.cfg, self.log)
        child.supplement = self.supplement
        tab.set_default_timeout(self.cfg["ui_timeout_ms"])
        try:
            tab.wait_for_load_state("domcontentloaded")
            child.auth()
            url, source = urlsplit(tab.url), urlsplit(self.page.url)
            if (url.scheme, url.netloc, url.path) != (source.scheme, source.netloc, spec["path"]):
                raise Problem("Tab mở từ Trích yếu không đúng trang chi tiết VB đi")
            for field in ("symbol", "issued"):
                value = tab.locator(spec[field])
                value.wait_for()
                if value.inner_text().strip() != getattr(doc,field).strip():
                    raise Problem("Số ký hiệu hoặc ngày ban hành trong tab chi tiết không khớp")
            groups = []
            for key, label in (("primary","Văn bản"), ("related","Danh sách văn bản liên quan")):
                group = tab.locator(spec[key])
                group.wait_for()
                links = group.locator(spec["download"])
                links.first.wait_for()
                groups.append((label, group, links))
            child.settled()
            tab.wait_for_timeout(350)
            total = 0
            for label, group, links in groups:
                expected = links.count()
                names = group.locator("a:visible").evaluate_all(
                    "items=>items.filter(a=>a.innerText.trim() && !a.querySelector('i')).length")
                if not expected or names != expected:
                    raise Problem(f"{label} • Số tên tệp và nút tải không khớp")
                child.fetch_many(links.all(),stage,label)
                total += expected
            if sum(links.count() for _,_,links in groups) != total:
                raise Problem("Danh sách tệp trong tab chi tiết thay đổi khi đang tải")
            return total
        except Error as exc:
            child.auth()
            raise Problem("Không đọc đủ thông tin hoặc nút tải trong tab chi tiết VB đi") from exc

    def from_summary(self, row, doc, stage, notes):
        timeout = self.cfg["popup_timeout_ms"]
        try:
            with self.page.expect_popup(timeout=timeout) as opened:
                row.locator(self.s["summary"]).click(timeout=timeout)
        except TimeoutError:
            self.auth()
            popup = self.loc("popup")
            if not popup.is_visible():
                notes.append("Không mở được Trích yếu, chuyển sang tải tệp chính ở cột 4")
                return None, 0
            # Một số giao diện dùng hộp thoại ngay trên bảng tra cứu.
            self.settled()
            links = popup.locator(self.s["related_files"]).all()
            if not links:
                raise Problem("Thiếu nút tải trong Danh sách văn bản liên quan")
            self.fetch_many(links,stage)
            popup.locator(self.s["close_popup"]).click()
            popup.wait_for(state="hidden")
            return None, len(links)

        tab = opened.value
        try:
            return self.tab_files(tab,doc,stage), 0
        finally:
            if not tab.is_closed():
                tab.close()
            if not self.page.is_closed():
                self.page.bring_to_front()

    def collect(self, doc, q, stage, notes):
        try:
            self.auth()
            row = self.loc("rows").nth(doc.index)
            self.verify_row(row,doc)
            extra = 0
            if doc.related:
                total, extra = self.from_summary(row,doc,stage,notes)
                if total is not None:
                    self.auth()
                    return total
                self.verify_row(row,doc)
            button = self.file_button(row)
            if button is None:
                self.guide(row,doc)
            else:
                button.click()
            detail,preview = self.loc("detail"),self.loc("preview")
            detail.or_(preview).first.wait_for()
            if preview.is_visible():
                raise Problem("Đã mở xem trước PDF thay cho danh sách tệp")
            expected = self.main_files(detail,stage)
            detail.locator(self.s["close"]).click()
            detail.wait_for(state="hidden")
            self.auth()
            return expected + extra
        except Error as exc:
            self.auth()
            if isinstance(exc,TimeoutError):
                raise Problem("Hết thời gian chờ mở danh sách tệp VB đi") from None
            raise
        finally:
            for key, close in (("preview","close_preview"),("popup","close_popup"),("detail","close")):
                try:
                    modal = self.loc(key)
                    if modal.is_visible():
                        modal.locator(self.s[close]).click(timeout=1500)
                        modal.wait_for(state="hidden",timeout=1500)
                except Error:
                    self.log("Không đóng được cửa sổ chi tiết VB đi")
