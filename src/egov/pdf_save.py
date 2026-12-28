"""Lưu PDF gốc từ liên kết xem của đúng dòng, không in lại trang web."""
import re
import time
from urllib.parse import unquote, urlsplit

from src.core.model import LoginRequired, Problem, clean
from playwright.sync_api import Error


def allowed_pdf(url, origin):
    try:
        target = urlsplit(url)
        parent = urlsplit(origin)
        if target.username or target.password or not unquote(target.path).lower().endswith(".pdf"):
            return False
        if (target.scheme, target.netloc) == (parent.scheme, parent.netloc):
            return target.scheme in ("http", "https") and bool(target.hostname)
        return (target.scheme == "https" and target.port in (None, 443)
                and target.hostname == "v4phutho-file.vnptioffice.vn"
                and target.path.startswith("/api/file/read-file/view/"))
    except ValueError:
        return False


def pdf_tab(tabs, origin):
    urls = {tab.url for tab in tabs if not tab.is_closed() and allowed_pdf(tab.url, origin)}
    return urls.pop() if len(urls) == 1 else None


class PreviewGuard:
    """Giữ trang hiện tại khi eGov yêu cầu mở PDF ngay trên tab này."""
    pattern = re.compile(r"/api/file/read-file/view/[^?#]+", re.I)

    def __init__(self, page):
        self.page = page
        self.origin = page.url
        self.urls = set()
        self.modal = page.locator(".modal:visible:has(iframe#pdf)")
        self.preexisting = self.modal.count() > 0
        self.handler = self.intercept
        page.route(self.pattern, self.handler)

    def intercept(self, route):
        req = route.request
        if (req.method == "GET" and req.is_navigation_request()
                and req.frame == self.page.main_frame and allowed_pdf(req.url,self.origin)):
            self.urls.add(req.url)
            # 204 giữ nguyên bảng, hộp tệp và thứ tự dòng trong Edge.
            route.fulfill(status=204)
        else:
            route.fallback()

    def current(self):
        if len(self.urls)>1:
            raise Problem("Nhiều liên kết xem PDF cho cùng một lần tải")
        if self.urls:
            return next(iter(self.urls))
        if not self.preexisting:
            frame = self.modal.locator("iframe#pdf")
            url = frame.evaluate_all("els=>els.length===1 ? els[0].src : ''")
            if allowed_pdf(url,self.origin):
                return url
        return None

    def close(self, log):
        if self.page.is_closed():
            return
        try:
            self.page.unroute(self.pattern,self.handler)
            if not self.preexisting and self.modal.count()==1:
                close = self.modal.locator("button#btn_close")
                if close.count()==1:
                    close.click(timeout=2500)
                else:
                    self.page.keyboard.press("Escape")
                self.modal.wait_for(state="hidden",timeout=3500)
        except Error:
            log("Không đóng được cửa sổ xem PDF")


def preview_link(page, link, name, tabs, timeout, guard):
    # Không dò tên từ toàn bộ tài liệu vì một văn bản có thể có nhiều PDF.
    handle = link.evaluate_handle("""a => {
        const row = a.closest('tr');
        const scope = row?.cells.length === 3 ? row.cells[1] : a.closest('span');
        const items = scope ? [...scope.querySelectorAll('a')].filter(e =>
            e !== a && !e.querySelector('i.fa-download') && e.innerText.trim()) : [];
        return items.length === 1 ? items[0] : null;
    }""")
    try:
        anchor = handle.as_element()
        if not anchor:
            return None
        url = anchor.evaluate("a => a.href")
        if allowed_pdf(url, page.url):
            return url
        if not name or not name.lower().endswith(".pdf") or not anchor.is_visible():
            return None
        if url and not (url.startswith("javascript:") or url.split("#")[0] == page.url.split("#")[0]):
            return None
        modal = page.locator(".modal:visible:has(iframe#pdf)")
        if modal.count():
            return None
        start = len(tabs)
        deadline = time.monotonic() + timeout
        try:
            anchor.click(timeout=timeout*1000)
            while time.monotonic() < deadline:
                url = guard.current() or pdf_tab(tabs[start:], page.url)
                if url:
                    return url
                frame = modal.locator("iframe#pdf")
                if frame.count()==1:
                    url = frame.evaluate("e=>e.src")
                    if allowed_pdf(url, page.url):
                        return url
                page.wait_for_timeout(100)
        finally:
            if modal.count()==1:
                close = modal.locator("button#btn_close")
                if close.count()==1:
                    close.click(timeout=2500)
                else:
                    page.keyboard.press("Escape")
                modal.wait_for(state="hidden", timeout=3500)
    finally:
        handle.dispose()
    return None


def save_pdf(page, url, name, stage, seconds):
    if not allowed_pdf(url, page.url):
        raise Problem("Địa chỉ xem PDF không phù hợp")
    if not name:
        name = clean(unquote(urlsplit(url).path.rsplit("/",1)[-1]))
    if not name.lower().endswith(".pdf"):
        raise Problem("Tên tệp không khớp với định dạng PDF")
    dest = stage / name
    if dest.exists():
        raise Problem("Hai tệp trong cùng văn bản trùng tên • " + name)
    if seconds <= 0:
        raise Problem("Quá thời gian lưu PDF")
    # Dùng phiên Edge hiện tại. Không ghi URL tạm hoặc thông tin phiên vào nhật ký.
    started = time.monotonic()
    response = page.context.request.get(url, timeout=max(1,int(seconds*1000)), max_redirects=0)
    try:
        if response.status in (401,403):
            raise LoginRequired
        if response.status != 200 or 'content-range' in response.headers:
            raise Problem(f"Không lấy được toàn bộ PDF • HTTP {response.status}")
        data = response.body()
        if (not data.startswith(b"%PDF-") or not data.rstrip().endswith(b"%%EOF")
                or not re.search(rb"startxref\s+\d+\s+%%EOF\s*$",data[-2048:])):
            raise Problem("Bản xem không phải PDF đầy đủ")
        if time.monotonic() - started > seconds:
            raise Problem("Quá thời gian lưu PDF")
        output = dest.open("xb")
        try:
            with output:
                output.write(data)
            if dest.stat().st_size != len(data):
                raise Problem("Ghi thiếu dữ liệu PDF")
        except (OSError,Problem):
            dest.unlink(missing_ok=True)
            raise
        return name
    finally:
        response.dispose()
