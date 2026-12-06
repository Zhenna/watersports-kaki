"""
What is true of one sport at one spot (spot_activities.config), cleaned before it goes to the page.

Pure, so it is unit-testable. Only the keys below are passed on, and only with the right type. Anything else in
the stored JSON is dropped, so a stray or malformed value cannot reach the page.

  lessons_here       true if lessons are run at this spot for this sport
  equipment_rental   true if equipment can be rented at this spot for this sport
  self_launch        true if people launch here on their own, with their own equipment and transport
  conditions_levels  the skill levels that are shown conditions here; missing means no limit
  note               one line shown under the spot name
  review_status      "reviewed" once an instructor has signed the wording off; anything else is shown as provisional

conditions_levels fails closed: if it is present but is not a list of known level names, it becomes an empty list,
which shows conditions to nobody, and never "no limit".
"""
from __future__ import annotations

LEVELS = ("never_tried", "beginner", "intermediate", "advanced")
REVIEW_STATUSES = ("unreviewed", "reviewed")
MAX_NOTE = 240


def _clean_note(value):
    if not isinstance(value, str):
        return None
    text = " ".join(value.split())
    if not text or len(text) > MAX_NOTE or any(ord(ch) < 32 for ch in text):
        return None
    return text


def public_config(raw) -> dict:
    if not isinstance(raw, dict):
        return {}
    out = {}
    for key in ("lessons_here", "equipment_rental", "self_launch"):
        if isinstance(raw.get(key), bool):
            out[key] = raw[key]
    if "conditions_levels" in raw:
        levels = raw["conditions_levels"]
        if isinstance(levels, list) and all(isinstance(x, str) and x in LEVELS for x in levels):
            out["conditions_levels"] = list(dict.fromkeys(levels))
        else:
            out["conditions_levels"] = []
    note = _clean_note(raw.get("note"))
    if note:
        out["note"] = note
    if "review_status" in raw:
        out["review_status"] = raw["review_status"] if raw["review_status"] in REVIEW_STATUSES else "unreviewed"
    return out


def catalog_item(slug, name, raw_config) -> dict:
    """One entry of /api/catalog/spots."""
    return {"slug": slug, "name": name, "config": public_config(raw_config)}
