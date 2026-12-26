import json
import os
from pathlib import Path

CONFIG = Path(__file__).resolve().parents[1] / "config" / "egov_selectors.json"
HOME = Path(os.environ.get("LOCALAPPDATA", Path.home())) / "PhuThoEGov"
DEFAULT_ROOT = r"H:\My Drive\VB Sở Y tế"


def settings():
    data = json.loads(CONFIG.read_text(encoding="utf-8-sig"))
    if (HOME / "preferences.json").exists():
        prefs = json.loads((HOME / "preferences.json").read_text(encoding="utf-8"))
        data["default_date"] = prefs["default_date"]
        data["root"] = prefs["root"]
    return data


def remember(field, root):
    HOME.mkdir(parents=True, exist_ok=True)
    temp = HOME / "preferences.tmp"
    temp.write_text(json.dumps(dict(default_date=field, root=root)), encoding="utf-8")
    temp.replace(HOME / "preferences.json")
