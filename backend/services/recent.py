"""Recent conditions choices of a signed-in member, kept free of the web framework and the database so they can be tested
on their own.

A choice is what the Your activity card holds: sport, spot, level, trip (rec or exp), route and craft, plus the short
label its chip shows ("Kayaking · Pasir Ris"). Two choices are the same when sport, spot, trip, route and craft match:
the level is not part of it, so a newer level replaces the older one on the same chip. A member keeps MAX_RECENT.

Private: shown only to the member, used for their shortcuts, group suggestions and totals (privacy notice).
"""
from __future__ import annotations

import re
import unicodedata

MAX_RECENT = 5
LABEL_MAX = 60
_SLUG = re.compile(r"^[a-z0-9_-]{1,80}$")
LIMITS = {"activity": 30, "spot": 60, "level": 30, "route": 80, "craft": 30}


class ChoiceError(Exception):
    """The choice can't be saved. The message is shown to the person."""


def _slug(value, field: str, required: bool) -> str:
    if value is None or value == "":
        if required:
            raise ChoiceError(f"Missing {field}.")
        return ""
    if not isinstance(value, str) or not _SLUG.match(value) or len(value) > LIMITS[field]:
        raise ChoiceError(f"That {field} isn't valid.")
    return value


def clean_label(raw) -> str:
    if not isinstance(raw, str):
        raise ChoiceError("Missing label.")
    text = unicodedata.normalize("NFC", raw)
    text = "".join(ch for ch in text if unicodedata.category(ch)[0] != "C")      # no control or format characters
    text = " ".join(text.split())
    if not text:
        raise ChoiceError("Missing label.")
    return text[:LABEL_MAX]


def clean_choice(body: dict) -> dict:
    """The saved form of a choice, or ChoiceError. route and craft are "" when there is none."""
    if not isinstance(body, dict):
        raise ChoiceError("That choice isn't valid.")
    trip = body.get("trip") or "rec"
    if trip not in ("rec", "exp"):
        raise ChoiceError("That trip isn't valid.")
    out = {
        "activity": _slug(body.get("activity"), "activity", True),
        "spot": _slug(body.get("spot"), "spot", True),
        "level": _slug(body.get("level"), "level", True),
        "trip": trip,
        "route": _slug(body.get("route"), "route", False),
        "craft": _slug(body.get("craft"), "craft", False),
        "label": clean_label(body.get("label")),
    }
    if trip == "rec":
        out["route"] = ""                       # a route only belongs to an expedition
    elif not out["route"]:
        raise ChoiceError("An expedition needs a route.")
    return out


def same_key(c: dict) -> tuple:
    return (c["activity"], c["spot"], c["trip"], c["route"], c["craft"])


def choice_view(row) -> dict:
    """What the app gets back. Empty route and craft read as null."""
    return {
        "activity": row.activity, "spot": row.spot, "level": row.level, "trip": row.trip,
        "route": row.route or None, "craft": row.craft or None, "label": row.label,
    }


def beyond_limit(rows_newest_first: list) -> list:
    """The rows to delete so at most MAX_RECENT remain."""
    return list(rows_newest_first[MAX_RECENT:])
