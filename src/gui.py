import re
from pathlib import Path

from PySide6.QtCore import QDate, QTime, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QWidget, QMainWindow, QComboBox, QSpinBox, QPushButton, QLineEdit, QCheckBox,
    QDateEdit, QVBoxLayout, QHBoxLayout, QLabel, QStackedWidget, QTabWidget,
    QPlainTextEdit, QProgressBar, QFileDialog, QMessageBox, QFrame, QSizePolicy
)

from src.core.model import Query, LABEL, Problem
from src.core.state import summary
from src.settings import HOME, DEFAULT_ROOT, remember
from src.worker import Worker


def spin(low, high, value, special=""):
    box = QSpinBox()
    box.setRange(low, high)
    box.setValue(value)
    box.setSpecialValueText(special)
    return box


def combo(*items):
    widget = QComboBox()
    widget.addItems(items)
    return widget


def button(text, slot, primary=False):
    widget = QPushButton(text)
    widget.setMinimumHeight(35)
    widget.clicked.connect(slot)
    if primary:
        widget.setObjectName("primary")
    return widget


def line(*items):
    box = QHBoxLayout()
    for item in items:
        if item is None:
            box.addStretch()
        elif isinstance(item, str):
            box.addWidget(QLabel(item))
        else:
            box.addWidget(item)
    return box


class Filters(QWidget):
    def __init__(self, kind, cfg):
        super().__init__()
        self.kind = kind
        now = QDate.currentDate()
        self.year = spin(1900, 2200, now.year())
        self.month = spin(1, 12, now.month())
        self.mode = combo("Khoảng ngày", "Danh sách số")
        if kind == "vbden":
            self.book = combo()
            self.book.setEditable(True)
            self.book.setInsertPolicy(QComboBox.NoInsert)
            self.year.valueChanged.connect(self.reset_books)
            self.reset_books(self.year.value())
            self.refresh = QPushButton("Lấy sổ từ eGov")
            self.refresh.setToolTip("Đăng nhập rồi lấy danh sách sổ đến của năm đã chọn")
        else:
            self.book = QLineEdit("Tất cả")
        self.field = combo("Ngày đến", "Ngày ban hành")
        self.field.setCurrentIndex(int(kind == "vbdi" or cfg["default_date"] == "issued"))
        self.extra = QCheckBox("Tải tệp phụ / ý kiến xử lý")
        self.start, self.end = QDateEdit(), QDateEdit()
        for box in (self.start, self.end):
            box.setDisplayFormat("dd/MM/yyyy")
            box.setCalendarPopup(True)
        self.quick()
        self.first = spin(1,99999,1)
        self.last = spin(0,99999,0,"Hết")
        self.numbers = QLineEdit()
        self.numbers.setPlaceholderText("Ví dụ  123, 124, 157")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(14,12,14,12)
        top = line(self.mode, "Năm", self.year, "Sổ văn bản", self.book)
        if kind == "vbden":
            top.addWidget(self.refresh)
        layout.addLayout(top)
        stack = QStackedWidget()
        dates, numbers = QWidget(), QWidget()
        dates.setLayout(line("Từ ngày", self.start, "Đến ngày", self.end, None,
                             "Tháng", self.month, button("Chọn tháng", self.quick),
                             button("Cả năm", lambda: self.quick(True))))
        numbers.setLayout(line("Số đi" if kind=="vbdi" else "Số đến", self.numbers))
        stack.addWidget(dates)
        stack.addWidget(numbers)
        stack.setMinimumHeight(58)
        self.mode.currentIndexChanged.connect(stack.setCurrentIndex)
        layout.addWidget(stack)
        pages = line("Từ trang", self.first, "Đến trang", self.last, None)
        if kind == "vbden":
            for item in (self.field, self.extra):
                pages.addWidget(item)
        else:
            self.field.hide()
            self.extra.hide()
        layout.addLayout(pages)

    def reset_books(self, year):
        books = ["Tất cả", f"SỔ VĂN BẢN ĐẾN {year}"]
        if year == 2026:
            books.append("SỔ VĂN BẢN ĐẾN 2026_1")
        self.book.clear()
        self.book.addItems(books)

    def set_books(self, year, books):
        if year != self.year.value():
            return
        selected = self.book.currentText()
        self.book.clear()
        self.book.addItems(list(dict.fromkeys(["Tất cả"] + books)))
        if selected in books:
            self.book.setCurrentText(selected)

    def quick(self, whole=False):
        y, m = self.year.value(), self.month.value()
        self.start.setDate(QDate(y, 1 if whole else m, 1))
        self.end.setDate(QDate(y, 12 if whole else m, 1).addMonths(1).addDays(-1))

    def date_field(self):
        return "received" if self.field.currentIndex() == 0 else "issued"

    def queries(self):
        numbers = [""]
        if self.mode.currentIndex():
            numbers = list(dict.fromkeys(filter(None, re.split(r"[\s,;]+", self.numbers.text()))))
            if not numbers:
                raise Problem(f"{LABEL[self.kind]} • Hãy nhập số cần tra cứu")
        book = self.book.currentText() if self.kind == "vbden" else self.book.text()
        for number in numbers:
            q = Query(self.kind, self.year.value(), "" if number else self.start.text(),
                      "" if number else self.end.text(), book.strip() or "Tất cả",
                      self.date_field(), number, self.first.value(), self.last.value(),
                      self.extra.isChecked())
            q.validate()
            yield q


class Window(QMainWindow):
    def __init__(self, cfg):
        super().__init__()
        self.setWindowTitle("eGov Phú Thọ  •  Lưu trữ văn bản")
        self.resize(1020, 700)
        self.busy = self.pending = self.closing = False
        self.worker = Worker(cfg)
        center = QWidget()
        self.setCentralWidget(center)
        main = QVBoxLayout(center)
        main.setContentsMargins(22,16,22,16)
        main.setSpacing(10)
        title = QLabel("Lưu trữ văn bản")
        title.setObjectName("title")
        self.status = QLabel("Chưa mở trình duyệt")
        self.status.setObjectName("status")
        main.addLayout(line(title, None, "eGov  /  Phú Thọ", self.status))
        self.options = QFrame()
        opts = QVBoxLayout(self.options)
        opts.setContentsMargins(0,0,0,0)
        self.target = combo("Chỉ Văn bản đi", "Chỉ Văn bản đến", "Cả hai  •  Đi → Đến")
        self.root = QLineEdit(cfg.get("root", DEFAULT_ROOT))
        self.download_mode = combo("Tải thông thường", "Kiểm tra và tải bổ sung")
        self.download_mode.setToolTip("Chế độ bổ sung mở từng văn bản, đối chiếu tên và chỉ tải tệp thiếu.")
        opts.addLayout(line(self.target, self.download_mode, "Thư mục gốc", self.root, button("Chọn…", self.browse)))
        self.tabs = QTabWidget()
        self.filters = {}
        for kind in LABEL:
            self.filters[kind] = Filters(kind,cfg)
            self.tabs.addTab(self.filters[kind], LABEL[kind])
        self.tabs.setSizePolicy(self.tabs.sizePolicy().horizontalPolicy(),
                                QSizePolicy.Fixed)
        self.target.currentIndexChanged.connect(self.targets)
        self.targets()
        opts.addWidget(self.tabs)
        main.addWidget(self.options)
        self.open_btn = button("1   Mở trình duyệt", lambda: self.submit("open", self.kinds()[0]))
        self.start_btn = button("2   Bắt đầu tải", lambda: self.start_job(False), True)
        self.pause_btn = button("Tạm dừng", self.pause)
        self.parallel = spin(1,3,3)
        self.parallel.setToolTip("Số tệp tải đồng thời trong một nhóm, tối đa 3")
        self.resume_btn = button("Tiếp tục", lambda: self.submit("resume",self.parallel.value()))
        self.retry_btn = button("Tải lại các mục lỗi", lambda: self.start_job(True))
        main.addLayout(line(self.open_btn,self.start_btn,self.pause_btn,self.resume_btn,None,
                            "Tệp cùng lúc",self.parallel,self.retry_btn))
        self.progress = QProgressBar()
        self.progress.setFormat("Chờ bắt đầu")
        self.progress.setValue(0)
        main.addWidget(self.progress)
        self.stats = QLabel()
        self.stats.setObjectName("stats")
        self.stats.setText("\n".join(summary({k:[0]*4 for k in LABEL})[:2]))
        main.addWidget(self.stats)
        now = QDate.currentDate()
        self.month, self.year = spin(1,12,now.month()), spin(1900,2200,now.year())
        self.audit_btn = button("Kiểm toán thư mục", self.audit)
        self.scope = combo("Cả hai", "VB đi", "VB đến")
        main.addLayout(line(self.scope, "Tháng", self.month, "Năm", self.year, self.audit_btn,
                            None, button("Mở báo cáo ↗", self.reports)))
        self.logs = QPlainTextEdit()
        self.logs.setReadOnly(True)
        self.logs.setMaximumBlockCount(10000)
        self.logs.setMinimumHeight(95)
        main.addWidget(self.logs,1)
        self.append("Đăng nhập thủ công trong trình duyệt. Không cung cấp mật khẩu cho phần mềm.")
        self.worker.log.connect(self.append)
        incoming = self.filters["vbden"]
        self.worker.books.connect(incoming.set_books)
        incoming.refresh.clicked.connect(lambda: self.submit("books",incoming.year.value()))
        self.worker.alert.connect(self.alert)
        self.worker.status.connect(self.status.setText)
        self.worker.progress.connect(self.progress_update)
        self.worker.ready.connect(self.ready)
        self.worker.finished.connect(self.ended)
        self.ready(False,False)
        self.worker.start()

    def kinds(self):
        return [["vbdi"],["vbden"], list(LABEL)][self.target.currentIndex()]

    def targets(self):
        for i,k in enumerate(LABEL):
            self.tabs.setTabEnabled(i,k in self.kinds())
        self.tabs.setCurrentIndex(list(LABEL).index(self.kinds()[0]))

    def browse(self):
        root = QFileDialog.getExistingDirectory(self,"Thư mục gốc",self.root.text())
        if root:
            self.root.setText(root)

    def reports(self):
        folder = HOME/"reports"
        folder.mkdir(parents=True, exist_ok=True)
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(folder)))

    def append(self, text):
        self.logs.appendPlainText(QTime.currentTime().toString("HH:mm:ss") + "   " + text)

    def alert(self, text):
        self.append(text)
        if not self.closing:
            QMessageBox.warning(self, "eGov Phú Thọ", text)

    def start_job(self, retry):
        if self.pending and QMessageBox.question(self,"Có phiên dang dở",
                "Bắt đầu phiên mới sẽ thay thế điểm tiếp tục hiện tại. Vẫn bắt đầu?",
                QMessageBox.Yes | QMessageBox.No, QMessageBox.No) != QMessageBox.Yes:
            return
        try:
            root = self.root.text().strip()
            args = self.kinds() if retry else [q for k in self.kinds() for q in self.filters[k].queries()]
            remember(self.filters["vbden"].date_field(),root)
            self.submit("retry" if retry else "start",root,args,self.parallel.value(),self.download_mode.currentIndex()==1)
        except (Problem,OSError) as exc:
            self.alert(str(exc))

    def audit(self):
        path = Path(self.root.text().strip())
        if not path.is_absolute() or not path.is_dir():
            self.alert("Không tìm thấy thư mục gốc")
            return
        kinds = [list(LABEL),["vbdi"],["vbden"]][self.scope.currentIndex()]
        self.submit("audit",path,kinds,self.year.value(),self.month.value())

    def pause(self):
        self.worker.pause.set()
        self.pause_btn.setEnabled(False)
        self.status.setText("Sẽ dừng sau văn bản hiện tại")

    def submit(self, action, *args):
        self.busy = True
        self.parallel.setEnabled(False)
        for w in (self.options,self.audit_btn,self.open_btn,self.start_btn,self.resume_btn,self.retry_btn):
            w.setEnabled(False)
        self.pause_btn.setEnabled(action in ("start","retry","resume"))
        self.status.setText("Đang xử lý…")
        self.worker.submit(action,*args)

    def progress_update(self, kind, page, total, counts):
        self.progress.setRange(0,total)
        self.progress.setValue(page)
        self.progress.setFormat(f"{LABEL[kind]}   •   Trang %v / %m")
        self.stats.setText("\n".join(summary(counts)[:2]))
        if not self.worker.pause.is_set():
            self.status.setText("Đang tải " + LABEL[kind])

    def ready(self, online, pending):
        self.busy, self.pending = False, pending
        self.parallel.setEnabled(True)
        for w in (self.options,self.audit_btn,self.open_btn):
            w.setEnabled(True)
        self.pause_btn.setEnabled(False)
        self.resume_btn.setEnabled(online and pending)
        self.start_btn.setEnabled(online)
        self.filters["vbden"].refresh.setEnabled(online)
        self.retry_btn.setEnabled(online)
        if pending and not online:
            self.status.setText("Có phiên dở • Mở trình duyệt để tiếp tục")

    def ended(self):
        if self.closing:
            self.close()

    def closeEvent(self, event):
        if self.worker.isRunning():
            event.ignore()
            if not self.closing:
                self.closing = True
                self.status.setText("Đang lưu tiến trình và đóng…")
                self.centralWidget().setEnabled(False)
                self.worker.stop()
        else:
            event.accept()
