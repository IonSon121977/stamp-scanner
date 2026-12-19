"""core.py -- logging, paths, JSON helpers, config and Vienna time. Imports nothing from sslib."""

import json
import logging
import os
from datetime import datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[2]
CONFIG_F = ROOT / "config" / "scanner.json"
DATA_DIR = ROOT / "data"
DOCS_DATA_DIR = ROOT / "docs" / "data"
VIENNA = ZoneInfo("Europe/Vienna")

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger("stamp-scanner")


def load_json(path, default):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except FileNotFoundError:
        return default
    except json.JSONDecodeError as e:
        log.warning(f"  {Path(path).name} is not valid JSON ({e}); starting from empty")
        return default


def save_json(path, data) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    tmp.replace(path)


def now_utc() -> datetime:
    return datetime.now(timezone.utc)


def vienna(dt: datetime) -> datetime:
    return dt.astimezone(VIENNA)


def parse_utc(text):
    """ISO time from eBay or our own files -> aware UTC datetime, or None."""
    if not text:
        return None
    try:
        dt = datetime.fromisoformat(str(text).replace("Z", "+00:00"))
    except ValueError:
        return None
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def load_config(path=None, env=None) -> dict:
    """config/scanner.json plus the e-mail secrets from the environment (never stored in a file)."""
    env = os.environ if env is None else env
    cfg = load_json(path or CONFIG_F, None)
    if cfg is None:
        raise FileNotFoundError(f"config missing: {path or CONFIG_F}")
    alerts = cfg.setdefault("alerts", {})
    for var, key in (("EMAIL_FROM", "email_from"), ("EMAIL_PASSWORD", "email_password"),
                     ("EMAIL_TO", "email_to")):
        alerts[key] = env.get(var, "")
    return cfg
