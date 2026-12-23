"""Settings and history, kept as plain files in the repo so the daily GitHub job can save them."""
import json, os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
JOBS = Path(os.environ.get("JOBREELS_JOBS", ROOT / "jobs"))
REELS = Path(os.environ.get("JOBREELS_OUT", ROOT / "out"))
DEFAULTS = {"max_years": 2, "keyword": "LINK", "page_name": "", "voice": "hf_alpha",
            "mix": {"hyderabad": 2, "india": 2, "international": 1},
            "ai_mode": "off", "ai_model": "haiku"}


def load(path, default):
    try: return json.loads(Path(path).read_text(encoding="utf-8"))
    except FileNotFoundError: return default


def save(path, obj):
    p = Path(path); p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(".tmp"); tmp.write_text(json.dumps(obj, indent=1, ensure_ascii=False), encoding="utf-8"); os.replace(tmp, p)


def settings(): return {**DEFAULTS, **load(ROOT / "settings.json", {})}
def secrets(): return {}
def history(): return load(JOBS / "history.json", {})
def log(text): print(text)
