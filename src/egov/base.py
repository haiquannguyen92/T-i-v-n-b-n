import re
import time
from playwright.sync_api import Error, TimeoutError

from src.core.model import Document, LoginRequired, Problem, clean, parse
from src.core.storage import complete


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
            const scope = anchor.closest('span') || tableRow;
            if(scope) {
                const names = [...scope.querySelectorAll('a')]
                    .filter(a => a !== anchor && !a.querySelector('i') && nameLike(a.innerText))
                    .map(a => a.innerText.trim());
                if(names.length === 1) return names[0];
            }
            for (const value of [anchor.getAttribute('download'), anchor.innerText,
                                 anchor.getAttribute('title')]) {
                if(nameLike(value)) return value.trim();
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
            for link in main:
                self.fetch(link, stage)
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
                    for link in links:
                        self.fetch(link, stage)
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

    def fetch(self, link, stage):
        remote = None
        if self.supplement is not None:
            remote = self.remote_name(link)
            if not self.supplement.need(remote):
                self.log(f"Đã có hoặc trùng trong danh sách • {remote}")
                return
            self.log(f"Tải bổ sung • {remote}")
        seconds = float(self.cfg["timeout_seconds"])
        retries = int(self.cfg["retries"])
        for attempt in range(retries + 1):
            self.auth()
            download = path = None
            try:
                start = time.monotonic()
                with self.page.expect_download(timeout=seconds*1000) as event:
                    link.click(timeout=min(self.cfg["ui_timeout_ms"], seconds*1000))
                download = event.value
                name = remote or clean(download.suggested_filename)
                if (stage / name).exists():
                    raise Problem("Hai tệp trong cùng văn bản trùng tên • " + name)
                path = stage / name
                # expect_download chỉ đợi sự kiện bắt đầu. Hủy truyền trên chính
                # vòng lặp của Playwright khi save_as đang chờ dữ liệu.
                loop = download._loop
                remaining = seconds - (time.monotonic()-start)
                timer = loop.call_later(max(0, remaining),
                                        lambda: loop.create_task(download._impl_obj.cancel()))
                try:
                    download.save_as(path)
                finally:
                    timer.cancel()
                if time.monotonic()-start > seconds:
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
                if attempt >= retries or (path is None and isinstance(exc, Problem)):
                    if isinstance(exc, Problem):
                        raise
                    raise Problem(f"Tải tệp thất bại sau {attempt+1} lần ({type(exc).__name__})") from None
                if path is not None:
                    path.unlink(missing_ok=True)
                self.log(f"Thử tải lại tệp {attempt+1}/{retries}")
                self.page.wait_for_timeout(min(5000, 500 * (attempt+1)))
            finally:
                if download is not None:
                    try:
                        download.delete()
                    except Error:
                        pass
