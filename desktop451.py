import os
import sys

def check():
    from tempfile import TemporaryDirectory
    from pathlib import Path
    with TemporaryDirectory(ignore_cleanup_errors=True) as temp:
        os.environ["LOCALAPPDATA"] = temp
        os.environ["QT_QPA_PLATFORM"] = "offscreen"
        from src.main import QApplication, Window, settings, STYLE
        from src.egov.browser import launch
        from playwright.sync_api import sync_playwright
        cfg = settings()
        app = QApplication(sys.argv)
        app.setStyle("Fusion")
        app.setStyleSheet(STYLE)
        win = Window(cfg)
        win.show()
        app.processEvents()
        win.worker.stop()
        if not win.worker.wait(15000) or not win.worker.state or not win.worker.pw:
            return 2
        win.close()
        with sync_playwright() as pw:
            ctx, tab = launch(pw,Path(temp)/"profile",cfg,headless=True)
            try:
                tab.set_content('<a download="test.txt" href="data:text/plain,OK">Test</a>')
                with tab.expect_download(timeout=15000) as event:
                    tab.locator("a").click()
                dest=Path(temp)/"test.txt"
                event.value.save_as(dest)
                if dest.read_bytes()!=b"OK":
                    return 3
            finally:
                ctx.close()
    return 0

if __name__ == "__main__":
    if sys.argv[1:]==["--self-test"]:
        try:
            sys.exit(check())
        except Exception:
            import traceback, tempfile
            with tempfile.NamedTemporaryFile(mode="w",encoding="utf8",prefix="egov-check-",suffix=".log",delete=False) as log:
                traceback.print_exc(file=log)
            sys.exit(4)
    from src.main import main
    sys.exit(main())
