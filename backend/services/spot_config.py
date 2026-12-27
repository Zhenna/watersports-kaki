"""
What is true of one sport at one spot (spot_activities.config), cleaned before it goes to the page.

Pure, so it is unit-testable. Only the keys below are passed on, and only with the right type. Anything else in
the stored JSON is dropped, so a stray or malformed value cannot reach the page.

  lessons_here       true if lessons are run at this spot for this sport
  equipment_rental   true if equipment can be rented at this spot for this sport
  self_launch        true if people launch here on their own, with their own equipment and transport
  show_tide          false hides the tide for this sport at this spot; missing means it is shown
  expedition         the expedition routes, start times and closing hours (services/expedition.py), cleaned there
  conditions_levels  the skill levels that are shown conditions here; missing means no limit
  note               one line shown under the spot name
  review_status      "reviewed" once an instructor has signed the wording off; anything else is shown as provisional
  crafts             the boats this sport offers here, in order: [{"key": "pico", "label": "Pico"}, ...]. The page asks
                     which one only when there is more than one. A list that is not well formed is dropped whole, so
                     the page asks nothing rather than offer a wrong boat.

conditions_levels fails closed: if it is present but is not a list of known level names, it becomes an empty list,
which shows conditions to nobody, and never "no limit". "Known" means the activity's own level keys when the caller
passes them (activities.config.levels, see services/levels.py), and the four original names otherwise.
"""
from __future__ import annotations

import re

from services.expedition import clean_expedition

LEVELS = ("never_tried", "beginner", "intermediate", "advanced")
REVIEW_STATUSES = ("unreviewed", "reviewed")
MAX_NOTE = 240
MAX_CRAFTS = 6
MAX_CRAFT_LABEL = 30
_CRAFT_KEY = re.compile(r"^[a-z][a-z0-9_]{0,19}$")


def clean_crafts(value):
    """The boat list, cleaned, or None if it is missing or not well formed in any way."""
    if not isinstance(value, list) or not 1 <= len(value) <= MAX_CRAFTS:
        return None
    out, seen = [], set()
    for item in value:
        if not isinstance(item, dict):
            return None
        key, label = item.get("key"), item.get("label")
        if not isinstance(key, str) or not _CRAFT_KEY.match(key) or key in seen or not isinstance(label, str):
            return None
        label = " ".join(label.split())
        if not 1 <= len(label) <= MAX_CRAFT_LABEL or any(ord(ch) < 32 for ch in label):
            return None
        seen.add(key)
        out.append({"key": key, "label": label})
    return out


def _clean_note(value):
    if not isinstance(value, str):
        return None
    text = " ".join(value.split())
    if not text or len(text) > MAX_NOTE or any(ord(ch) < 32 for ch in text):
        return None
    return text


def resolve_craft(wanted: "str | None", crafts) -> "str | None":
    """The boat to use: the wanted one if the spot offers it, otherwise the first it lists. None when it lists none."""
    keys = [c["key"] for c in crafts or []]
    if not keys:
        return None
    return wanted if wanted in keys else keys[0]


def rules_for_craft(rows, craft: "str | None") -> list:
    """The rows for this boat, or, when there are none for it, the rows for any boat (craft empty)."""
    mine = [r for r in rows if craft is not None and getattr(r, "craft", None) == craft]
    return mine or [r for r in rows if getattr(r, "craft", None) is None]


def public_config(raw, levels=None) -> dict:
    if not isinstance(raw, dict):
        return {}
    allowed = tuple(levels) if levels is not None else LEVELS
    out = {}
    for key in ("lessons_here", "equipment_rental", "self_launch", "show_tide"):
        if isinstance(raw.get(key), bool):
            out[key] = raw[key]
    expedition = clean_expedition(raw.get("expedition"), allowed)
    if expedition:
        out["expedition"] = expedition
    if "conditions_levels" in raw:
        levels = raw["conditions_levels"]
        if isinstance(levels, list) and all(isinstance(x, str) and x in allowed for x in levels):
            out["conditions_levels"] = list(dict.fromkeys(levels))
        else:
            out["conditions_levels"] = []
    note = _clean_note(raw.get("note"))
    if note:
        out["note"] = note
    if "review_status" in raw:
        out["review_status"] = raw["review_status"] if raw["review_status"] in REVIEW_STATUSES else "unreviewed"
    crafts = clean_crafts(raw.get("crafts"))
    if crafts:
        out["crafts"] = crafts
    # The rental here needs this level or above (the page warns anyone below it); and who rents, as people know them
    if isinstance(raw.get("rental_min_level"), str) and raw["rental_min_level"] in allowed:
        out["rental_min_level"] = raw["rental_min_level"]
        op = _clean_note(raw.get("rental_operator"))
        if op and len(op) <= 40:
            out["rental_operator"] = op
    return out


def activity_listed(config, include_private: bool = False) -> bool:
    """Whether an activity is in the catalog. Public once activities.config.conditions_enabled is true.
    conditions_preview lists it in preview mode only, so it can be tried on private spots without appearing on the
    public site. Anything but a real true is not listed."""
    cfg = config if isinstance(config, dict) else {}
    return cfg.get("conditions_enabled") is True or (bool(include_private) and cfg.get("conditions_preview") is True)


def catalog_item(slug, name, raw_config, levels=None) -> dict:
    """One entry of /api/catalog/spots. levels is the activity's own level keys, or None for the original four."""
    return {"slug": slug, "name": name, "config": public_config(raw_config, levels)}
