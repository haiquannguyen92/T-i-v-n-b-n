import os
import shutil
import time
import tempfile
import unicodedata
from pathlib import Path
from uuid import uuid4

from .model import LABEL, Problem, clean

TEMP = (".crdownload", ".tmp", ".part")


def check_root(root):
    if not str(root).strip() or not Path(root).is_absolute() or not Path(root).is_dir():
        raise Problem("Thư mục gốc chưa tồn tại hoặc ổ đĩa chưa kết nối")
    try:
        with tempfile.NamedTemporaryFile(dir=root, prefix=".egov-") as f:
            f.write(b"1")
            f.flush()
            os.fsync(f.fileno())
    except OSError:
        raise Problem("Không ghi được vào thư mục gốc") from None


def complete(path):
    return (path.is_file() and not path.name.lower().endswith(TEMP)
            and path.stat().st_size > 0)


def existing(dest):
    if dest.is_symlink():
        raise Problem("Đích là liên kết")
    return sum(map(complete, dest.iterdir())) if dest.exists() else 0


def quarantine(home, kind, stage):
    dest = home / "failed_staging" / kind / stage.name
    dest.parent.mkdir(parents=True, exist_ok=True)
    if dest.exists():
        dest.rename(dest.with_name(dest.name + "-" + uuid4().hex[:10]))
    stage.rename(dest)


def staging(home, kind, number):
    stage = home / "staging" / kind / clean(number)
    if stage.exists():
        quarantine(home, kind, stage)
    stage.mkdir(parents=True)
    return stage


def wait_size(path, expected):
    # Google Drive có thể trả lại kích thước cũ ngay sau khi đóng tệp.
    for delay in (0, .1, .25, .5, 1, 2, 3):
        if delay:
            time.sleep(delay)
        try:
            info = path.stat()
            if info.st_size == expected:
                return info
        except FileNotFoundError:
            continue
    raise Problem(f"Chưa xác nhận đủ {expected} byte trên ổ đích • {path.name}")


def copy_checked(src, scratch):
    size = src.stat().st_size
    with src.open("rb") as source, scratch.open("xb") as target:
        shutil.copyfileobj(source, target, 1024 * 1024)
        target.flush()
        if target.tell() != size:
            raise Problem(f"Ghi thiếu dữ liệu • {src.name}")
    wait_size(scratch, size)


def publish(stage, dest, expected):
    files = list(stage.iterdir())
    if not expected or len(files) != expected or not all(map(complete, files)):
        raise Problem("Thiếu tệp, tệp tạm hoặc tệp 0 byte")
    sizes = {f.name: f.stat().st_size for f in files}

    def verify(folder):
        if (existing(folder) != expected
                or any((folder / n).stat().st_size != s for n, s in sizes.items())):
            raise Problem("Số lượng hoặc kích thước tệp tại đích không khớp")

    if existing(dest):
        raise Problem("Đích vừa xuất hiện tệp, dừng để tránh ghi đè")
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = Path(tempfile.mkdtemp(dir=dest.parent, prefix=".egov-"))
    try:
        for f in files:
            copy_checked(f, tmp / f.name)
        verify(tmp)
        # Chỉ gỡ thư mục trống. Giữ nguyên mọi tệp cũ, kể cả 0 byte.
        if dest.exists():
            try:
                dest.rmdir()
            except OSError:
                raise Problem("Đích có tệp tạm hoặc 0 byte, cần kiểm toán trước") from None
        tmp.rename(dest)
        try:
            verify(dest)
        except Exception:
            dest.rename(tmp)
            raise
    finally:
        if tmp.exists():
            shutil.rmtree(tmp)
    shutil.rmtree(stage, ignore_errors=True)


def name_key(name):
    return unicodedata.normalize("NFC", name).casefold()


class Supplement:
    """Theo dõi một văn bản. Chỉ đưa tệp mới vào đích khi đã lấy đủ nhóm."""
    def __init__(self, dest):
        self.dest = dest
        self.old = self.scan()
        self.seen = set()
        self.missing = {}
        self.checked = 0

    def scan(self):
        if self.dest.is_symlink():
            raise Problem("Thư mục đích là liên kết")
        if not self.dest.exists():
            return {}
        return {name_key(p.name): p for p in self.dest.iterdir()}

    def need(self, name):
        key = name_key(name)
        self.checked += 1
        if key in self.seen:
            return False
        self.seen.add(key)
        if key in self.old:
            p = self.old[key]
            if p.is_symlink() or not complete(p):
                raise Problem(f"Trùng tên với tệp 0 byte, tệp tạm hoặc mục không hợp lệ. Giữ nguyên {name}")
            return False
        self.missing[key] = name
        return True

    def commit(self, stage, expected):
        if expected != self.checked or not self.seen:
            raise Problem("Chưa kiểm tra đủ tên tệp trên eGov")
        files = list(stage.iterdir())
        if ({name_key(p.name) for p in files} != set(self.missing)
                or len(files) != len(self.missing) or not all(map(complete, files))):
            raise Problem("Chưa tải đủ các tệp cần bổ sung")
        current = self.scan()
        for key in self.seen - self.missing.keys():
            if key not in current or current[key].is_symlink() or not complete(current[key]):
                raise Problem("Tệp đã có thay đổi khi đang kiểm tra. Hãy kiểm tra lại.")
        if not files:
            stage.rmdir()
            return 0
        if not self.dest.exists():
            publish(stage, self.dest, len(files))
            return len(files)
        if self.missing.keys() & current.keys():
            raise Problem("Có tệp cùng tên vừa xuất hiện. Giữ nguyên đích, hãy kiểm tra lại.")
        # Chuẩn bị ở cùng ổ đĩa. Không đổi tên hay sao chép lại thư mục cũ.
        with tempfile.TemporaryDirectory(dir=self.dest.parent, prefix=".egov-") as folder:
            tmp = Path(folder)
            for src in files:
                scratch = tmp / src.name
                copy_checked(src, scratch)
            added = []
            try:
                for src in files:
                    scratch, dst = tmp / src.name, self.dest / src.name
                    if os.name == "nt":
                        # Windows từ chối rename nếu đích đã có tên này.
                        scratch.rename(dst)
                    else:
                        os.link(scratch, dst)
                    added.append((dst, dst.stat()))
                    info = wait_size(dst, src.stat().st_size)
                    added[-1] = (dst, info)
                final = self.scan()
                if any(key not in final or not complete(final[key]) for key in self.seen):
                    raise Problem("Thiếu tệp sau khi bổ sung")
            except Exception:
                for dst, info in reversed(added):
                    if dst.exists() and not dst.is_symlink() and dst.stat() == info:
                        dst.unlink()
                raise
        shutil.rmtree(stage, ignore_errors=True)
        return len(files)


def audit(root, kinds, year, month):
    for kind in kinds:
        base = Path(root) / f"{LABEL[kind]} năm {year}" / f"Tháng {month:02d}"
        yield f"{LABEL[kind]} • {month:02d}/{year}"
        days = sorted(d for d in base.iterdir() if d.is_dir()) if base.is_dir() else []
        if not days:
            yield "Không có dữ liệu"
        for day in days:
            folders = [d for d in day.iterdir() if d.is_dir() and not d.name.startswith(".egov-")]
            count, notes = 0, []
            for folder in folders:
                files = [f for f in folder.iterdir() if f.is_file()]
                count += len(files)
                if not files:
                    notes.append(f"Thư mục rỗng • {folder}")
                for f in files:
                    if not f.stat().st_size:
                        notes.append(f"Tệp 0 byte • {f}")
                    elif not complete(f):
                        notes.append(f"Tệp tạm • {f}")
            yield f"Ngày {day.name} • {len(folders)} thư mục, {count} tệp"
            yield from notes
