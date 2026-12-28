import queue
from dataclasses import replace
from threading import Event

from PySide6.QtCore import QThread, Signal
from playwright.sync_api import sync_playwright

from src.core.engine import Engine, Paused, reason
from src.core.model import LoginRequired, Problem, LABEL
from src.core.state import State
from src.core.storage import audit, check_root
from src.egov.browser import address, launch
from src.egov.vbden_adapter import VBDenAdapter
from src.egov.vbdi_adapter import VBDiAdapter
from src.settings import HOME


class Worker(QThread):
    books = Signal(int, list)
    log = Signal(str)
    progress = Signal(str, int, int, dict)
    ready = Signal(bool, bool)
    alert = Signal(str)
    status = Signal(str)

    def __init__(self, config):
        super().__init__()
        self.cfg = config
        self.commands = queue.Queue()
        self.pause = Event()
        self.ctx = self.page = None

    def submit(self, action, *args):
        self.pause.clear()
        self.commands.put((action, args))

    def stop(self):
        self.pause.set()
        self.commands.put(("stop", ()))

    def online(self):
        return self.page is not None and not self.page.is_closed()

    def run(self):
        try:
            self.state = State(HOME)
            with sync_playwright() as pw:
                self.pw = pw
                try:
                    self.loop()
                finally:
                    if self.ctx:
                        self.ctx.close()
        except Exception as exc:
            self.alert.emit("Không thể duy trì phiên • " + reason(exc))
        finally:
            if hasattr(self, "state"):
                self.state.db.close()

    def update(self):
        self.ready.emit(self.online(), bool(self.state.pending()))

    def loop(self):
        self.update()
        while True:
            try:
                action, args = self.commands.get(timeout=.2)
            except queue.Empty:
                if self.page is not None:
                    try:
                        self.page.wait_for_timeout(30)
                    except Exception:
                        self.page = None
                        self.update()
                continue
            if action == "stop":
                return
            try:
                self.execute(action, *args)
            except (LoginRequired, Paused) as exc:
                job = self.state.pending()
                current = job["queries"][job["index"]]
                msg = f"Tạm dừng • {LABEL[current['kind']]} • Trang {job['page']} • Dòng {job['row']+1}"
                self.status.emit(msg)
                self.log.emit(msg)
                if isinstance(exc, LoginRequired):
                    self.alert.emit("Hãy đăng nhập lại trong trình duyệt rồi bấm Tiếp tục.")
                elif str(exc):
                    self.alert.emit(str(exc))
            except Exception as exc:
                self.status.emit("Đã dừng")
                self.alert.emit(reason(exc))
            finally:
                self.update()

    def execute(self, action, *args):
        if action == "audit":
            for line in audit(*args):
                self.log.emit(line)
            self.status.emit("Đã kiểm toán")
            return
        if action == "open":
            if not self.online():
                if self.ctx:
                    self.ctx.close()
                self.ctx, self.page = launch(self.pw, HOME / "profile", self.cfg)
            self.page.goto(address(self.cfg, args[0]), wait_until="domcontentloaded")
            self.page.bring_to_front()
            self.status.emit("Đăng nhập trong trình duyệt")
            self.log.emit("Tự đăng nhập và giải CAPTCHA nếu có, sau đó bấm Bắt đầu tải hoặc Tiếp tục.")
            return
        if not self.online():
            raise Problem("Hãy mở trình duyệt trước")
        if action == "books":
            year = args[0]
            try:
                adapter = VBDenAdapter(self.page,self.cfg,self.log.emit)
                self.page.goto(address(self.cfg,"vbden"),wait_until="domcontentloaded")
                names = adapter.book_names(year)
            except LoginRequired:
                raise Problem("Hãy đăng nhập eGov rồi bấm Lấy sổ từ eGov.") from None
            self.books.emit(year,names)
            self.status.emit(f"Đã cập nhật sổ đến năm {year}")
            return
        if action == "resume":
            parallel = args[0] if args else 3
            job = self.state.pending()
            if not job:
                raise Problem("Không có phiên đang dở")
        else:
            root, queries, parallel, supplement = args
            check_root(root)
            if action == "retry":
                queries = self.state.retry(queries, root)
            if supplement:
                queries = [replace(q,supplement=True) for q in queries]
            job = self.state.begin(root, queries)
        for q in job["queries"]:
            address(self.cfg, q["kind"])
        cfg = dict(self.cfg, parallel=max(1,min(3,int(parallel))))
        self.log.emit(f"Tải đồng thời tối đa {cfg['parallel']} tệp")
        adapters = {cls.kind: cls(self.page, cfg, self.log.emit)
                    for cls in (VBDiAdapter, VBDenAdapter)}
        adapters["vbdi"].on_guidance = self.status.emit
        for adapter in adapters.values():
            adapter.is_paused = self.pause.is_set
        Engine(self.state, adapters, self.cfg, self.log.emit,
               self.progress.emit, self.pause.is_set).run(job)
        self.status.emit("Đã hoàn tất")
