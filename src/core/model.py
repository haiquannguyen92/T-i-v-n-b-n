from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
import re

LABEL = {"vbdi": "VB đi", "vbden": "VB đến"}
SAVED, SKIP, ERROR = "Đã lưu", "Bỏ qua", "Lỗi"


class LoginRequired(Exception):
    pass


class Problem(Exception):
    """Thông báo an toàn để hiển thị, không chứa HTML, URL hay cookie."""


def parse(value):
    try:
        return datetime.strptime(value.strip(), "%d/%m/%Y").date()
    except ValueError:
        raise Problem("Ngày trống hoặc sai định dạng dd/mm/yyyy") from None


def clean(value):
    result = re.sub(r'[/\\:*?"<>|]', ".", value.strip())
    if (not result or result.endswith(".") or len(result) > 255
            or re.search(r"[\x00-\x1f]", result)
            or re.match(r"(?i)^(con|prn|aux|nul|com[1-9]|lpt[1-9]) *(?:\.|$)", result)):
        raise Problem("Tên tệp hoặc thư mục không hợp lệ trên Windows")
    return result


@dataclass(frozen=True)
class Query:
    kind: str
    year: int
    start: str = ""
    end: str = ""
    book: str = "Tất cả"
    field: str = "issued"
    number: str = ""
    first: int = 1
    last: int = 0
    extra: bool = False
    supplement: bool = False

    def validate(self):
        if self.kind not in LABEL or self.field not in ("issued", "received"):
            raise Problem("Loại văn bản hoặc trường ngày không hợp lệ")
        if self.kind == "vbdi" and self.field != "issued":
            raise Problem("VB đi dùng ngày ban hành")
        if self.first < 1 or (self.last and self.last < self.first):
            raise Problem("Khoảng trang không hợp lệ")
        if self.number:
            if not re.fullmatch(r"[0-9]+", self.number):
                raise Problem("Mỗi số tra cứu chỉ gồm chữ số")
        elif parse(self.start) > parse(self.end):
            raise Problem("Từ ngày phải trước hoặc bằng đến ngày")


@dataclass(frozen=True)
class Document:
    number: str
    symbol: str
    issued: str
    received: str = ""
    agency: str = ""
    related: bool = False
    index: int = 0
    year: str = ""

    def date(self, query):
        return getattr(self, query.field)

    def matches(self, query):
        if not query.number:
            return True
        if self.number != query.number:
            return False
        if query.kind == "vbdi":
            return parse(self.issued).year == query.year
        return (self.year or str(parse(self.received).year)) == str(query.year)

    def folder(self, root, query, fallback=True):
        d = parse(self.date(query))
        symbol = self.symbol.strip()
        if query.kind == "vbden":
            # Chỉ chuẩn hóa thư mục. Giữ nguyên ký hiệu khi đối chiếu và ghi báo cáo.
            symbol = symbol.rstrip(" .") or symbol
        if symbol.casefold() in ("", "không số"):
            if not fallback or query.kind != "vbden":
                raise Problem("Thiếu số ký hiệu")
            symbol = "SoDen_" + clean(self.number)
        return (Path(root) / f"{LABEL[query.kind]} năm {d.year:04d}"
                / f"Tháng {d.month:02d}" / f"{d.day:02d}" / clean(symbol))
