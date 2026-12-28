import re
import time
from collections import deque
from playwright.sync_api import Error, TimeoutError

from src.core.model import Document, LoginRequired, Problem, clean, parse
from src.core.storage import complete
from .pdf_save import PreviewGuard, pdf_tab, preview_link, save_pdf


class Adapter:
    def __init__(self, page, config, log=print):
        self.page, self.cfg, self.log = page, config, log
        self.s = config[self.kind]
        self.supplement = None

    def collect_missing(self, doc, q, stage, notes, plan):
        self.supplement = plan
        try:
            count = self.collect(doc, q, stage, notes)
            if any("Không mở được" in note for note in notes):
                notes.append("Chưa đối chiếu được tệp liên quan")
            return count
        finally:
            self.supplement = None

    @staticmethod
    def remote_name(link):
        # Đọc tên cạnh đúng nút tải. Không dùng địa chỉ xem trước hay bấm
        # nút để dò tên, vì thao tác đó có thể tải lại tệp sẵn có.
        value = link.evaluate(r"""anchor => {
            const nameLike = s => s && /\.[^\s.]{1,15}$/u.test(s.trim());
            const tableRow = anchor.closest('tr');
            const full = s => nameLike(s) && !s.includes('…') && !s.includes('...');
            for(const scope of [anchor.closest('span'), tableRow]) {
                if(!scope) continue;
                const names = [...scope.querySelectorAll('a')]
                    .filter(a => a !== anchor && !a.querySelector('i.fa-download'))
                    .map(a => [a.innerText,a.title,a.getAttribute('data-original-title')]
                        .find(full)?.trim()).filter(Boolean);
                if(names.length === 1) return names[0];
                if(tableRow && scope===tableRow && tableRow.cells.length===3) {
                    const cell = tableRow.cells[1];
                    for(const s of [cell.title,cell.innerText]) {
                        if(full(s) && !s.trim().includes('\n')) return s.trim();
                    }
                }
            }
            for (const value of [anchor.getAttribute('download'), anchor.innerText,
                                 anchor.getAttribute('title')]) {
                if(full(value)) return value.trim();
            }
            return '';
        }""")
        if not value or "…" in value or "..." in value:
            raise Problem("Không đọc được tên tệp đầy đủ trên eGov, chưa tải để tránh trùng")
        return clean(value)

    def loc(self, key):
        return self.page.locator(self.s[key])

    def auth(self):
        if self.page.is_closed():
            raise Problem("Trình duyệt đã đóng, hãy mở lại")
        if (re.search(self.cfg["login_url"], self.page.url, re.I)
                or self.page.locator(self.cfg["login"]).first.is_visible()):
            raise LoginRequired

    def ready(self, key):
        self.auth()
        self.loc(key).first.wait_for()
        if self.s.get("loading"):
            self.loc("loading").first.wait_for(state="hidden")
        self.auth()

    def set_value(self, key, value):
        control = self.loc(key)
        kind = control.evaluate("el => el.tagName === 'SELECT' ? 'select' : el.type")
        if kind == "select":
            control.select_option(label=value)
        else:
            if kind == "date" and value:
                value = parse(value).isoformat()
            control.fill(value)
            control.press("Tab")

    def search(self, q):
        try:
            self.page.goto(self.s["url"], wait_until="domcontentloaded")
            self.ready("year")
            self.set_value("year", str(q.year))
            self.set_value("book", q.book)
            self.additional_filters(q)
            self.set_value("number", q.number)
            self.set_value("start", "" if q.number else q.start)
            self.set_value("end", "" if q.number else q.end)
            self.loc("search").click()
            self.ready("ready")
        except Error:
            self.auth()
            raise

    def integer(self, key):
        match = re.search(r"\d+", self.loc(key).inner_text())
        if not match:
            raise Problem("Không đọc được thanh phân trang")
        return int(match[0])

    def read(self, target):
        try:
            self.auth()
            if self.loc("empty").first.is_visible():
                if target != 1:
                    raise Problem("Trang yêu cầu không tồn tại")
                return [], 1
            total = self.integer("total")
            current = self.integer("current")
            if not current or not current <= target <= total:
                raise Problem("Khoảng trang vượt quá kết quả")
            while current < target:
                self.loc("next").click()
                self.auth()
                current += 1
                self.page.wait_for_function(
                    "([sel,num]) => Number(document.querySelector(sel)?.innerText.match(/\\d+/)?.[0]) === num",
                    arg=[self.s["current"], current])
                self.ready("ready")
            return self.read_rows(), total
        except Error:
            self.auth()
            raise

    def read_rows(self):
        self.ready("rows")
        data = self.loc("rows").evaluate_all("""(rows,cols) => rows.map((row,index)=>{
                const d = {index};
                for(const [key,sel] of Object.entries(cols)) {
                  const e = sel && row.querySelector(sel);
                  const v = e?.innerText?.trim() || '';
                  d[key] = key === 'related' ? !!e && !/^(không|0|no|-)$/i.test(v)
                    && !!(v || e.querySelector('button,img,i,svg') || e.matches('a,button,img,i,svg')) : v;
                }
                return d;
            })""", self.s["columns"])
        if not data or any(not d.get("number") for d in data):
            raise Problem("Không nhận diện được cột số văn bản")
        return [Document(**d) for d in data]

    def extras(self, detail, q):
        return []

    def collect(self, doc, q, stage, notes):
        try:
            self.auth()
            row = self.loc("rows").nth(doc.index)
            if row.locator(self.s["columns"]["number"]).inner_text().strip() != doc.number:
                raise Problem("Thứ tự bảng đã thay đổi")
            row.locator(self.s["open"]).click()
            detail = self.loc("detail")
            if self.s.get("preview"):
                preview = self.loc("preview")
                detail.and_(self.page.locator(":visible")).or_(preview).first.wait_for()
                if preview.is_visible():
                    preview.locator(self.s["close_preview"]).click()
                    preview.wait_for(state="hidden")
                    raise Problem("Đã mở xem trước PDF thay cho chi tiết. Kiểm tra selector mở văn bản.")
            self.ready("detail")
            files = detail.locator(self.s["main"])
            files.first.wait_for(state="attached")
            main = files.all() + self.extras(detail, q)
            expected = len(main)
            self.fetch_many(main,stage)
            if doc.related:
                summaries = detail.locator(self.s["summary"]).all()
                if not summaries:
                    notes.append("Không mở được popup liên quan • thiếu Trích yếu")
                for button in summaries:
                    try:
                        button.click(timeout=self.cfg["popup_timeout_ms"])
                        self.loc("popup").wait_for(timeout=self.cfg["popup_timeout_ms"])
                    except Error:
                        self.auth()
                        notes.append("Không mở được popup liên quan")
                        continue
                    popup = self.loc("popup")
                    if self.s.get("loading"):
                        self.loc("loading").first.wait_for(state="hidden")
                    links = popup.locator(self.s["related_files"]).all()
                    if not links:
                        raise Problem("Thiếu tệp trong popup liên quan")
                    expected += len(links)
                    self.fetch_many(links,stage)
                    popup.locator(self.s["close_popup"]).click()
                    popup.wait_for(state="hidden")
            self.auth()
            return expected
        except Error as exc:
            self.auth()
            if isinstance(exc, TimeoutError):
                raise Problem("Hết thời gian chờ chi tiết hoặc thiếu tệp") from None
            raise
        finally:
            for key, close in (("popup", "close_popup"), ("detail", "close")):
                try:
                    scope = self.loc(key)
                    if scope.is_visible():
                        scope.locator(self.s[close]).click(timeout=1500)
                        scope.wait_for(state="hidden", timeout=1500)
                except Error:
                    self.log("Không đóng được cửa sổ chi tiết")

    def start_download(self, link, seconds, opened, guard):
        # Chỉ nghe tab mẹ và tab con do chính thao tác tải mở ra.
        downloads = []
        def accepted(download):
            downloads.append(download)

        def popup(tab):
            tab.on("download", accepted)

        self.page.on("download", accepted)
        self.page.on("popup", popup)
        try:
            deadline = time.monotonic() + min(seconds, 60)
            link.click(timeout=min(self.cfg["ui_timeout_ms"], seconds*1000))
            preview_since = None
            while not downloads:
                if guard and guard.current():
                    raise TimeoutError("Đã nhận liên kết xem PDF")
                if guard and self.page.url != guard.origin and not link.count():
                    raise Problem("Tab tải đã rời bảng tệp khi mở PDF")
                if opened and pdf_tab(opened,self.page.url):
                    preview_since = preview_since or time.monotonic()
                    if time.monotonic()-preview_since >= .6:
                        raise TimeoutError("Edge mở trình xem PDF")
                if time.monotonic() >= deadline:
                    raise TimeoutError("Chưa nhận sự kiện tải tệp")
                self.page.wait_for_timeout(100)
            return downloads[0]
        finally:
            self.page.remove_listener("download", accepted)
            self.page.remove_listener("popup", popup)
            for tab in opened:
                tab.remove_listener("download", accepted)

    def fetch(self, link, stage):
        self.fetch_many([link],stage)

    def fetch_many(self, links, stage, label=""):
        # Edge bắt đầu truyền ngay khi phát download. Mỗi lần chỉ bấm một nút
        # để sự kiện khớp đúng tệp. Các lượt truyền có thể chạy đồng thời.
        limit = max(1,min(3,int(self.cfg.get("parallel",3))))
        pending = deque()
        try:
            for index,link in enumerate(links,1):
                if len(pending) >= limit:
                    next(pending.popleft(),None)
                if label:
                    action = "Kiểm tra" if self.supplement is not None else "Đang tải"
                    self.log(f"{action} {label} {index}/{len(links)}")
                task = self._transfer(link,stage,limit>1)
                if next(task,False):
                    pending.append(task)
            while pending:
                next(pending.popleft(),None)
        finally:
            for task in pending:
                task.close()

    def _transfer(self, link, stage, defer):
        remote = None
        if self.supplement is not None:
            remote = self.remote_name(link)
            if not self.supplement.need(remote):
                self.log(f"Đã có hoặc trùng trong danh sách • {remote}")
                return
            self.log(f"Tải bổ sung • {remote}")
        seconds = float(self.cfg["timeout_seconds"])
        retries = int(self.cfg["retries"])
        label = remote
        if label is None:
            try:
                label = self.remote_name(link)
            except Problem:
                pass
        for attempt in range(retries + 1):
            self.auth()
            opened = []
            guard = PreviewGuard(self.page) if not label or label.lower().endswith(".pdf") else None
            track = opened.append
            self.page.on("popup", track)
            tracking = True
            download = path = None
            try:
                start = time.monotonic()
                download = self.start_download(link, seconds, opened, guard)
                name = remote or clean(download.suggested_filename)
                # Sự kiện tải chỉ báo bắt đầu. Hủy truyền trên chính
                # vòng lặp của Playwright khi save_as đang chờ dữ liệu.
                loop = download._loop
                remaining = seconds - (time.monotonic()-start)
                timer = loop.call_later(max(0, remaining),
                                        lambda: loop.create_task(download._impl_obj.cancel()))
                try:
                    if defer and not opened and attempt == 0:
                        self.page.remove_listener("popup",track)
                        tracking = False
                        if guard:
                            guard.close(self.log)
                            guard = None
                        try:
                            yield True
                        except GeneratorExit:
                            try:
                                download.cancel()
                            except Error:
                                pass
                            raise
                    if (stage / name).exists():
                        raise Problem("Hai tệp trong cùng văn bản trùng tên • " + name)
                    path = stage / name
                    download.save_as(path)
                finally:
                    timer.cancel()
                if not defer and time.monotonic()-start > seconds:
                    raise Problem("Quá thời gian tải tệp")
                if not complete(path):
                    raise Problem("Tệp 0 byte hoặc chưa hoàn chỉnh")
                with path.open("rb") as handle:
                    header = handle.read(512).lower().lstrip()
                if header.startswith((b"<!doctype html", b"<html")):
                    path.unlink()
                    raise LoginRequired
                self.auth()
                return
            except (Error, OSError, Problem) as exc:
                self.auth()
                if guard and self.page.url != guard.origin and not link.count():
                    raise Problem("Tab tải đã rời bảng tệp khi mở PDF") from None
                if not (path is None and isinstance(exc, Problem)) and (
                        not label or label.lower().endswith(".pdf")):
                    if not tracking:
                        self.page.on("popup",track)
                        tracking = True
                    if not guard:
                        guard = PreviewGuard(self.page)
                    try:
                        url = guard.current() or pdf_tab(opened,guard.origin)
                        if not url and label:
                            if not link.count():
                                raise Problem("Nút tải đã biến mất khỏi bảng tệp")
                            url = preview_link(self.page,link,label,opened,min(seconds,8),guard)
                        if url:
                            if path is not None:
                                path.unlink(missing_ok=True)
                            self.log("Nút tải không trả tệp • Đang lưu từ bản xem PDF")
                            saved = save_pdf(self.page,url,label,stage,seconds)
                            self.log("Đã lưu PDF gốc • " + saved)
                            return
                    except (Error,OSError,Problem) as fallback:
                        self.auth()
                        if not link.count():
                            raise Problem("Không còn bảng tệp sau khi mở bản xem PDF") from None
                        detail = str(fallback) if isinstance(fallback,Problem) else type(fallback).__name__
                        self.log("Chưa lưu được bản xem PDF • " + detail)
                        if attempt >= retries:
                            raise Problem("Lưu PDF dự phòng thất bại • " + detail) from None
                if attempt >= retries or (path is None and isinstance(exc, Problem)):
                    if isinstance(exc, Problem):
                        raise
                    raise Problem(f"Tải tệp thất bại sau {attempt+1} lần ({type(exc).__name__})") from None
                if path is not None:
                    path.unlink(missing_ok=True)
                self.log(f"Thử tải lại tệp {attempt+1}/{retries} • {type(exc).__name__}")
                self.page.wait_for_timeout(min(5000, 500 * (attempt+1)))
            finally:
                if tracking:
                    self.page.remove_listener("popup", track)
                if guard:
                    guard.close(self.log)
                for tab in opened:
                    try:
                        if not tab.is_closed():
                            tab.close()
                    except Error:
                        self.log("Không đóng được tab phụ của tệp")
                if download is not None:
                    try:
                        download.delete()
                    except Error:
                        pass
