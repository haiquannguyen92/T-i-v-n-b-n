import os
import time
os.environ.setdefault("QT_QPA_PLATFORM","offscreen")
from PySide6.QtWidgets import QApplication
from src.gui import Window
from src.main import STYLE
from src.settings import settings


def test_gui(tmp_path, monkeypatch):
    monkeypatch.setattr("src.worker.HOME", tmp_path)
    monkeypatch.setattr("src.settings.HOME", tmp_path)
    app = QApplication.instance() or QApplication([])
    app.setStyleSheet(STYLE)
    w = Window(settings())
    w.show()
    try:
        app.processEvents()
        w.target.setCurrentIndex(2)
        assert w.kinds() == ["vbdi","vbden"]
        out = w.filters["vbdi"]
        out.year.setValue(2024)
        out.month.setValue(2)
        out.quick()
        assert list(out.queries())[0].end == "29/02/2024"
        incoming = w.filters["vbden"]
        incoming.year.setValue(2026)
        assert incoming.book.count()==3
        incoming.book.setCurrentIndex(2)
        assert next(incoming.queries()).book=="SỔ VĂN BẢN ĐẾN 2026_1"
        incoming.year.setValue(2025)
        assert next(incoming.queries()).book=="Tất cả"
        incoming.set_books(2025,["Tất cả","Sổ bổ sung"])
        incoming.book.setCurrentIndex(1)
        assert next(incoming.queries()).book=="Sổ bổ sung"
        incoming.mode.setCurrentIndex(1)
        incoming.numbers.setText("5, 7; 5")
        qs = list(incoming.queries())
        assert [q.number for q in qs] == ["5","7"] and not qs[0].start
        w.root.setText(str(tmp_path))
        w.audit()
        for _ in range(100):
            app.processEvents()
            if "Không có dữ liệu" in w.logs.toPlainText():
                break
            time.sleep(.03)
        assert "Không có dữ liệu" in w.logs.toPlainText()
        assert w.download_mode.currentIndex()==0
        assert w.parallel.value()==3 and w.parallel.maximum()==3
        w.parallel.setValue(2)
        w.download_mode.setCurrentIndex(1)
        submitted=[]
        monkeypatch.setattr(w,"submit",lambda *args:submitted.append(args))
        w.start_job(False)
        assert submitted[0][0]=="start" and submitted[0][-1] is True
        assert submitted[0][-2]==2
    finally:
        w.close()
        assert w.worker.wait(5000)
        app.processEvents()


def test_main_startup_and_second_instance(tmp_path):
    """Chạy điểm vào như run.bat trong tiến trình Qt riêng, không dùng hồ sơ thật."""
    import subprocess
    import sys
    script = """
import sys, runpy
from pathlib import Path
from PySide6.QtCore import QTimer, QLockFile
from PySide6.QtWidgets import QMessageBox
from src import settings, worker, gui
settings.HOME = worker.HOME = Path(sys.argv[1])
lock = QLockFile(str(settings.HOME / 'app.lock'))
opened = []
warnings = []
original = gui.Window.show
def show(window):
    original(window)
    opened.append(window.isVisible() and not lock.tryLock(0))
    QTimer.singleShot(150, window.close)
gui.Window.show = show
QMessageBox.warning = lambda *args: warnings.append(args[-1])
expected = int(sys.argv[2])
if expected:
    assert lock.tryLock(0)
try:
    runpy.run_module('src.main', run_name='__main__')
except SystemExit as exc:
    assert exc.code == expected
if expected:
    assert not opened and len(warnings) == 1
    lock.unlock()
else:
    assert opened == [True] and not warnings
    assert lock.tryLock(0)
    lock.unlock()
"""
    for expected in ("0", "1"):
        subprocess.run([sys.executable, "-B", "-c", script, str(tmp_path), expected],
                       check=True, timeout=45, env={**os.environ, "QT_QPA_PLATFORM":"offscreen"})
