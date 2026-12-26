import sys
from PySide6.QtCore import QLockFile
from PySide6.QtWidgets import QApplication, QMessageBox

from src.gui import Window
from src.settings import HOME, settings

STYLE = """
QWidget {font: 10pt 'Segoe UI'; color: #18334b;}
QMainWindow {background:#f3f6fa;}
QLabel#title {font: 700 18pt 'Segoe UI';color:#103760;}
QLabel#stats {background:white;border:1px solid #d3e0ea;border-radius:7px;
 padding:9px 14px;font:600 10pt 'Segoe UI';}
QLabel#status {background:#daf1ed;color:#115e58;border-radius:10px;padding:6px 12px;}
QPushButton,QLineEdit,QTabWidget::pane {
 background:white;border:1px solid #c7d6e3;border-radius:5px;padding:6px;}
QSpinBox,QDateEdit,QComboBox {min-height:29px;background:white;}
QPushButton {padding:5px 13px;font-weight:600;color:#125390;}
QPushButton:hover {background:#ecf5ff;border-color:#438dcc;}
QPushButton#primary {background:#1066b4;color:white;border-color:#1066b4;}
QPushButton:disabled,QPushButton#primary:disabled {background:#e6ecf2;color:#7f90a3;border-color:#d6dfe9;}
QTabBar::tab {padding:7px 24px;color:#5f758d;}
QTabBar::tab:selected {background:#fff;color:#1066b4;border-top:3px solid #1066b4;font-weight:600;}
QTabBar::tab:disabled {color:#a8b4c5;}
QPlainTextEdit {background:#10283f;color:#deebf7;border:0;border-radius:7px;padding:10px;
 font:10pt 'Consolas';selection-background-color:#256797;}
QProgressBar {text-align:center;background:#e2eaf3;border-radius:5px;min-height:24px;font-weight:600;}
QProgressBar::chunk {background:#8cddd1;border-radius:5px;}
"""


def main():
    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    app.setStyleSheet(STYLE)
    HOME.mkdir(exist_ok=True,parents=True)
    lock = QLockFile(str(HOME / "app.lock"))
    if not lock.tryLock(0):
        QMessageBox.warning(None,"eGov","Phần mềm đang chạy.")
        return 1
    try:
        window = Window(settings())
    except Exception as exc:
        QMessageBox.critical(None,"Lỗi khởi động",str(exc))
        return 1
    window.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
