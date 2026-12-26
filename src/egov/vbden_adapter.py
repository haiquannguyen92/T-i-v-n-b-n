from dataclasses import replace
from urllib.parse import urlsplit

from playwright.sync_api import Error, TimeoutError

from src.core.model import Problem, parse
from .vbdi_adapter import CMUAdapter, norm


class VBDenAdapter(CMUAdapter):
    kind = "vbden"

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
            return self.main_files(dialog,stage)
        finally:
            if not self.page.is_closed() and dialog.is_visible():
                dialog.locator(self.s["close"]).click()
                dialog.wait_for(state="hidden")

    def detail_files(self, row, doc, q, stage, notes):
        spec = self.s["detail_tab"]
        try:
            with self.page.expect_popup(timeout=self.cfg["ui_timeout_ms"]) as popup:
                row.locator(self.s["summary"]).click()
        except TimeoutError:
            self.auth()
            notes.append("Không mở được tab chi tiết VB đến từ Trích yếu")
            return None
        page = popup.value
        child = VBDenAdapter(page,self.cfg,self.log)
        child.supplement = self.supplement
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
                field = page.locator(spec[key])
                field.wait_for()
                if field.inner_text().strip() != wanted:
                    raise Problem("Số đến, ký hiệu hoặc ngày trong tab chi tiết không khớp")
            if not child.loc("detail").is_visible():
                view = page.locator(spec["view"])
                view.or_(child.loc("detail")).first.wait_for()
                if not child.loc("detail").is_visible():
                    view.click()
            expected = child.dialog_files(stage)
            for key, enabled, title in (("related",doc.related,"văn bản liên quan"),
                                        ("extra",q.extra,"tệp phụ / ý kiến xử lý")):
                if not enabled:
                    continue
                links = page.locator(spec[key]).locator(spec["download"]).all()
                if not links:
                    notes.append("Không thấy nút tải " + title + " trong chi tiết VB đến")
                for link in links:
                    child.fetch(link,stage)
                expected += len(links)
            child.auth()
            return expected
        except Error:
            child.auth()
            raise Problem("Không đọc được chi tiết hoặc danh sách tệp VB đến") from None
        finally:
            if not page.is_closed():
                page.close()
            if not self.page.is_closed():
                self.page.bring_to_front()

    def collect(self, doc, q, stage, notes):
        try:
            self.auth()
            row = self.loc("rows").nth(doc.index)
            self.verify(row,doc)
            icon = row.locator(self.s["open"])
            if q.extra or doc.related or not icon.is_visible():
                count = self.detail_files(row,doc,q,stage,notes)
                if count is not None:
                    return count
                self.verify(row,doc)
            if not self.loc("detail").is_visible():
                if not icon.is_visible():
                    raise Problem("Không có nút Xem file đính kèm cho số đến này")
                icon.click()
            return self.dialog_files(stage)
        except Error:
            self.auth()
            raise Problem("Không mở được bảng tệp VB đến hoặc thiếu nút tải ở cột Thao tác") from None
