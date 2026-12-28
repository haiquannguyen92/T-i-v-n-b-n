import re
import time
import unicodedata
from dataclasses import replace
from urllib.parse import unquote, urlsplit

from playwright.sync_api import Error

from src.core.model import Problem, parse, clean
from .pdf_save import PreviewGuard, pdf_tab, save_pdf
from .vbdi_adapter import CMUAdapter, norm


class Unavailable(Problem):
    """Không mở được bảng tệp, chưa bắt đầu đối chiếu hoặc tải."""


class VBDenAdapter(CMUAdapter):
    kind = "vbden"

    def book_names(self, year):
        self.ready("form")
        self.select_control("year",str(year))
        self.settled()
        opts = self.loc("book").locator("option:not([disabled])")
        opts.first.wait_for(state="attached")
        end = time.monotonic() + self.cfg["ui_timeout_ms"]/1000
        last = []
        while time.monotonic() < end:
            self.auth()
            names = opts.evaluate_all("items=>items.map(o=>o.label.trim()).filter(Boolean)")
            if names == last and len(names)>1:
                return names
            last = names
            self.page.wait_for_timeout(250)
        if not last:
            raise Problem("Không thấy danh sách sổ văn bản đến")
        return last

    def search(self, q):
        self.query = q
        # Cổng chỉ cung cấp cặp ô ngày đến. Không dùng khoảng ban hành
        # làm ngày đến vì văn bản thường được tiếp nhận muộn hơn.
        if not q.number and q.field == "issued":
            self.log(f"Đối chiếu Ngày ban hành trong sổ đến năm {q.year} • Trang theo kết quả eGov")
            q = replace(q, start=f"01/01/{q.year}", end=f"31/12/{q.year}")
        super().search(q)

    def check_table(self):
        headers = [norm(h) for h in self.loc("table").locator("thead th").all_inner_texts()]
        expected = {1:"so den", 2:"so ky hieu", 4:"trich yeu", 6:"co quan ban hanh",
                    7:"ngay ban hanh", 8:"ngay den", 9:"vb phuc dap"}
        if len(headers) != 11 or any(headers[i] != label for i,label in expected.items()):
            raise Problem("Bảng VB đến không đúng cấu trúc 11 cột. Đã dừng để tránh tải nhầm.")

    def read(self, target):
        docs, total = super().read(target)
        q = self.query
        if not q.number and q.field == "issued":
            start, end = parse(q.start), parse(q.end)
            def matches(doc):
                try:
                    return start <= parse(doc.issued) <= end
                except Problem:
                    return True  # Lõi ghi lỗi ngày thiếu hoặc không hợp lệ.
            docs = [d for d in docs if matches(d)]
        return docs, total

    def verify(self, row, doc):
        for key in ("number","symbol","received","issued"):
            actual = row.locator(self.s["columns"][key]).inner_text().strip()
            if actual != getattr(doc,key):
                raise Problem("Thứ tự bảng VB đến thay đổi. Đã dừng mở dòng này.")

    def dialog_files(self, stage):
        dialog = self.loc("detail")
        try:
            self.ready("detail")
            rows = dialog.locator(self.s["file_rows"])
            rows.first.wait_for()
            self.settled()
            for row in rows.all():
                row.locator(self.s["main"]).wait_for()
            self.started_files = True
            return self.main_files(dialog,stage)
        except Error:
            if self.started_files:
                raise
            raise Unavailable("Chưa thấy danh sách tệp hoặc nút tải") from None
        finally:
            if not self.page.is_closed() and dialog.is_visible():
                close = dialog.locator(self.s["close"])
                if close.is_visible():
                    close.click(timeout=2500)
                else:
                    self.page.keyboard.press("Escape")
                dialog.wait_for(state="hidden", timeout=3500)

    def single_pdf(self, url, tab, stage):
        name = clean(unicodedata.normalize("NFC",unquote(urlsplit(url).path.rsplit("/",1)[-1])))
        if self.supplement is not None and not self.supplement.need(name):
            self.log("Đã có • " + name)
            return 1
        self.log("Cột 4 • Một PDF • " + name)
        if tab is not None:
            # Trình xem Edge có thể ẩn thanh công cụ trong shadow DOM đóng.
            button = tab.locator("pdf-viewer #download:visible, #toolbar #download:visible, "
                                 "pdf-viewer [aria-label='Download']:visible, "
                                 "pdf-viewer [aria-label='Tải xuống']:visible").first
            try:
                button.wait_for(timeout=1600)
                with tab.expect_download(timeout=5000) as event:
                    button.click(timeout=2000)
                download = event.value
                try:
                    path = stage / name
                    download.save_as(path)
                    with path.open("rb") as stream:
                        header = stream.read(5)
                        stream.seek(max(0,path.stat().st_size-2048))
                        if header==b"%PDF-" and stream.read().rstrip().endswith(b"%%EOF"):
                            return 1
                finally:
                    download.delete()
            except Error:
                pass
            (stage / name).unlink(missing_ok=True)
        self.log("Lưu PDF gốc từ liên kết của trình xem")
        save_pdf(self.page,url,name,stage,self.cfg["timeout_seconds"])
        return 1

    def from_icon(self, icon, stage):
        tabs, downloads = [], []
        opened, received = tabs.append, downloads.append
        guard = PreviewGuard(self.page)
        self.page.on("popup",opened)
        self.page.on("download",received)
        dialog = self.loc("detail")
        try:
            icon.click(timeout=self.cfg["ui_timeout_ms"])
            end = time.monotonic()+self.cfg["ui_timeout_ms"]/1000
            while time.monotonic()<end:
                self.auth()
                if dialog.is_visible():
                    break
                if downloads:
                    self.started_files=True
                    item=downloads[0]
                    name=clean(item.suggested_filename)
                    if self.supplement is None or self.supplement.need(name):
                        dest=stage/name
                        item.save_as(dest)
                        with dest.open("rb") as stream:
                            header=stream.read(512).lower().lstrip()
                        if not header or header.startswith((b"<!doctype html",b"<html")):
                            raise Problem("Tệp tải trực tiếp trống hoặc là trang web")
                    return 1
                url=pdf_tab(tabs,guard.origin) or guard.current()
                if url:
                    self.started_files=True
                    tab=next((p for p in tabs if p.url==url and not p.is_closed()),None)
                    return self.single_pdf(url,tab,stage)
                self.page.wait_for_timeout(100)
            else:
                raise Unavailable("Chưa thấy PDF hoặc bảng tệp ở cột 4")
        except Error:
            self.auth()
            if self.started_files:
                raise Problem("Không lưu được tệp mở từ cột 4") from None
            raise Unavailable("Không mở được biểu tượng tệp ở cột 4") from None
        finally:
            self.page.remove_listener("popup",opened)
            self.page.remove_listener("download",received)
            guard.close(self.log)
            for item in downloads:
                try:
                    item.delete()
                except Error:
                    pass
            for tab in tabs:
                try:
                    if not tab.is_closed():
                        tab.close()
                except Error:
                    self.log("Không đóng được tab PDF")
            if tabs and not self.page.is_closed():
                self.page.bring_to_front()
        return self.dialog_files(stage)

    def detail_files(self, row, doc, q, stage, notes, main=True):
        spec = self.s["detail_tab"]
        try:
            with self.page.expect_popup(timeout=self.cfg["ui_timeout_ms"]) as popup:
                row.locator(self.s["summary"]).click()
        except Error:
            self.auth()
            raise Unavailable("Không mở được tab chi tiết VB đến từ Trích yếu") from None
        page = popup.value
        child = VBDenAdapter(page,self.cfg,self.log)
        child.supplement = self.supplement
        child.started_files = False
        step = "tải trang chi tiết"
        try:
            page.set_default_timeout(self.cfg["ui_timeout_ms"])
            page.wait_for_load_state("domcontentloaded")
            child.auth()
            url, origin = urlsplit(page.url), urlsplit(self.page.url)
            if (url.scheme,url.netloc,url.path) != (origin.scheme,origin.netloc,spec["path"]):
                raise Problem("Sai trang chi tiết VB đến")
            for key in ("number","received","symbol","issued"):
                wanted = getattr(doc,key)
                if not wanted or (key == "symbol" and wanted.casefold()=="không số"):
                    continue
                step = "đọc trường " + {"number":"Số đến","received":"Ngày đến",
                                         "symbol":"Số ký hiệu","issued":"Ngày ban hành"}[key]
                field = page.locator(spec[key])
                field.wait_for()
                if not field.inner_text().strip():
                    field.filter(has_text=re.compile(r"\S")).wait_for()
                if field.inner_text().strip() != wanted:
                    raise Problem("Số đến, ký hiệu hoặc ngày trong tab chi tiết không khớp")
            step = "mở nút Xem"
            if main and not child.loc("detail").is_visible():
                view = page.locator(spec["view"] + ":visible")
                view.or_(child.loc("detail")).first.wait_for()
                if not child.loc("detail").is_visible():
                    view.click()
            step = "đọc bảng tệp"
            expected = child.dialog_files(stage) if main else 0
            step = "đọc tệp liên quan"
            for key, enabled, title in (("related",doc.related,"văn bản liên quan"),
                                        ("extra",q.extra,"tệp phụ / ý kiến xử lý")):
                if not enabled:
                    continue
                links = page.locator(spec[key]).locator(spec["download"]).all()
                if not links:
                    notes.append("Không thấy nút tải " + title + " trong chi tiết VB đến")
                selected = []
                for link in links:
                    if self.supplement is not None and not main:
                        try:
                            child.remote_name(link)
                        except Problem:
                            notes.append("Chưa kiểm tra " + title + " vì thiếu tên hợp lệ")
                            continue
                    selected.append(link)
                child.fetch_many(selected,stage,title)
                expected += len(selected)
            child.auth()
            if not main and not expected:
                notes.append("Chỉ kiểm tra tệp chính")
            return expected
        except (Error, Problem) as exc:
            if not page.is_closed():
                child.auth()
            if isinstance(exc, Problem) and not page.is_closed():
                raise
            if not child.started_files:
                raise Unavailable("Không mở được chi tiết VB đến khi " + step) from None
            raise Problem("Lỗi tab chi tiết khi " + step) from None
        finally:
            try:
                if not page.is_closed():
                    page.close()
                if not self.page.is_closed():
                    self.page.bring_to_front()
            except Error:
                self.auth()

    def collect(self, doc, q, stage, notes):
        try:
            self.auth()
            row = self.loc("rows").nth(doc.index)
            icon = row.locator(self.s["open"])
            self.started_files = False
            self.verify(row,doc)
            try:
                if not icon.is_visible():
                    raise Unavailable("Không có biểu tượng tệp ở cột 4")
                count = self.from_icon(icon,stage)
            except Unavailable as exc:
                self.log(f"{exc} • Thử mở Trích yếu")
                self.verify(row,doc)
                return self.detail_files(row,doc,q,stage,notes)
            if q.extra or doc.related:
                self.verify(row,doc)
                try:
                    count += self.detail_files(row,doc,q,stage,notes,main=False)
                except Unavailable as exc:
                    notes.append(f"{exc} • Chỉ kiểm tra tệp chính")
            return count
        except Error:
            self.auth()
            raise Problem("Không mở được bảng tệp VB đến hoặc thiếu nút tải ở cột Thao tác") from None
