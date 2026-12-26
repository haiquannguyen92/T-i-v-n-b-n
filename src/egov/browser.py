import json
from urllib.parse import urlsplit

from src.core.model import Problem


def launch(pw, profile, config, headless=False):
    prefs = profile / "Default" / "Preferences"
    prefs.parent.mkdir(exist_ok=True, parents=True)
    data = json.loads(prefs.read_text("utf-8")) if prefs.exists() else {}
    data["credentials_enable_service"] = False
    data.setdefault("profile", {})["password_manager_enabled"] = False
    prefs.write_text(json.dumps(data), encoding="utf-8")
    context = pw.chromium.launch_persistent_context(
        str(profile), channel=config["channel"] or None, headless=headless,
        accept_downloads=True, no_viewport=True,
        args=["--no-first-run", "--disable-sync", "--disable-save-password-bubble"])
    pages = [p for p in context.pages if not p.url.startswith(("edge://", "chrome://"))]
    page = pages[0] if pages else context.new_page()
    for other in pages[1:]:
        other.close()
    page.set_default_timeout(config["ui_timeout_ms"])
    return context, page


def address(config, kind):
    url = config[kind]["url"]
    parts = urlsplit(url)
    if parts.scheme != "https" or parts.netloc != "egov.phutho.vn":
        raise Problem("URL phải thuộc https://egov.phutho.vn")
    return url
