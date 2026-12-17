"""
When guidance may be shown. No database imports, so this can be tested on its own.

Two independent switches, read from the environment, or from backend/.env when the environment doesn't set them
(the environment wins, so Render's settings always apply):
  WSK_SHOW_PRIVATE_SPOTS=1    local testing: also shows non-public spots. Never set on the live server.
  WSK_PROVISIONAL_GUIDANCE=1  show guidance from rules and sectors no instructor has reviewed yet.
                              The page keeps labelling it provisional. Off unless set.
"""
import os
from functools import lru_cache
from pathlib import Path

from services.conditions_rules import WindSector


ENV_FILE = Path(__file__).resolve().parents[1] / ".env"       # backend/.env, wherever the server was started from


@lru_cache(maxsize=4)
def _file_values(path: str) -> dict:
    """KEY=VALUE lines of a .env file (comments, blank lines and an optional "export " skipped; quotes removed).
    Read once per path; a missing or unreadable file is empty."""
    out = {}
    try:
        text = Path(path).read_text(encoding="utf-8")
    except OSError:
        return out
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        if line.startswith("export "):
            line = line[len("export "):].lstrip()
        key, value = line.split("=", 1)
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
            value = value[1:-1]
        elif " #" in value:
            value = value.split(" #", 1)[0].rstrip()
        out[key.strip()] = value
    return out


def _switch(name: str) -> bool:
    value = os.getenv(name)
    if value is None:
        value = _file_values(str(ENV_FILE)).get(name)
    return value == "1"


def preview_mode() -> bool:
    """Local testing only: allows non-public spots and unreviewed rules and sectors."""
    return _switch("WSK_SHOW_PRIVATE_SPOTS")


def provisional_guidance() -> bool:
    """Show guidance from unreviewed rules and sectors, labelled provisional. Does not show private spots."""
    return _switch("WSK_PROVISIONAL_GUIDANCE")


def select_sectors(rows, activity_id, allow_unreviewed: bool) -> list:
    """Wind sectors for one activity: those for every activity (activity_id empty) or this one.
    Unreviewed sectors are included only when allow_unreviewed is true."""
    return [
        WindSector(s.from_deg, s.to_deg, s.direction_class)
        for s in rows
        if (s.activity_id is None or s.activity_id == activity_id)
        and (allow_unreviewed or s.reviewed_by)
    ]
