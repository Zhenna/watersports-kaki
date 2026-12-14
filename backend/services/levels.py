"""
Skill levels are data, per activity: activities.config.levels.

Every activity that has no "levels" in its config keeps the four it always had, so nothing changes for it. An activity
that sets its own list (kayaking uses certificate levels) gets exactly that list. Pure, so it is unit-testable.

  key      lowercase letters, digits and underscores, starting with a letter, up to 20 characters
  label    what the page shows, up to 40 characters
  learner  true for the level that is shown the learner card instead of conditions (default false)

Fail closed: if "levels" is present but is not a valid list, the activity has no levels at all, which accepts no
level and shows conditions to nobody. It never falls back to the old four.

KNOWN_KEYS is the short list the routes use to turn away junk before any database work. The database check in
conditions_repo is the real one. Tests keep KNOWN_KEYS in step with the kayak and sailing migrations.
"""
from __future__ import annotations

import re

DEFAULT_LEVELS = (
    {"key": "never_tried", "label": "Never tried", "learner": True},
    {"key": "beginner", "label": "Beginner", "learner": False},
    {"key": "intermediate", "label": "Intermediate", "learner": False},
    {"key": "advanced", "label": "Advanced", "learner": False},
)
EXTRA_KEYS = ("no_cert", "star_1", "star_2", "star_3_plus")
SAILING_KEYS = ("dinghy_1", "dinghy_2")          # sailing also uses no_cert, which is already in EXTRA_KEYS
KNOWN_KEYS = tuple(l["key"] for l in DEFAULT_LEVELS) + EXTRA_KEYS + SAILING_KEYS
DEFAULT_KEYS = tuple(l["key"] for l in DEFAULT_LEVELS)

MAX_LEVELS = 8
MAX_LABEL = 40
MAX_HINT = 160
_KEY = re.compile(r"^[a-z][a-z0-9_]{0,19}$")


def levels_for(config) -> list:
    """The level list for an activity's config: [{"key", "label", "learner"}, ...]. [] means none are valid."""
    if not isinstance(config, dict) or "levels" not in config:
        return [dict(l) for l in DEFAULT_LEVELS]
    raw = config["levels"]
    if not isinstance(raw, list) or not 1 <= len(raw) <= MAX_LEVELS:
        return []
    out, seen = [], set()
    for item in raw:
        if not isinstance(item, dict):
            return []
        key, label = item.get("key"), item.get("label")
        if not isinstance(key, str) or not _KEY.match(key) or key in seen:
            return []
        if not isinstance(label, str):
            return []
        label = " ".join(label.split())
        if not 1 <= len(label) <= MAX_LABEL or any(ord(ch) < 32 for ch in label):
            return []
        learner = item.get("learner", False)
        if not isinstance(learner, bool):
            return []
        seen.add(key)
        out.append({"key": key, "label": label, "learner": learner})
    return out


def level_hint_for(config):
    """A short line shown under the level picker (activities.config.level_hint), or None. It explains what the levels
    mean for this activity. Anything that is not a short plain line is dropped, never shown."""
    if not isinstance(config, dict):
        return None
    hint = config.get("level_hint")
    if not isinstance(hint, str):
        return None
    hint = " ".join(hint.split())
    if not 1 <= len(hint) <= MAX_HINT or any(ord(ch) < 32 for ch in hint):
        return None
    return hint


_GRADE = re.compile(r"^([A-Za-z]+) (Level \d+)$")


def level_phrase(config, level, activity_name):
    """The level and the sport as words, for sentences the page shows: "2 Star kayaking", or "Level 1 dinghy" for a
    level that is a grade of a kind of boat ("Dinghy Level 1"). None for an activity with the original four levels,
    whose sentences stay as they always were."""
    if not is_custom(config):
        return None
    label = next((l["label"] for l in levels_for(config) if l["key"] == level), None)
    if not label:
        return None
    m = _GRADE.match(label)
    if m:
        return f"{m.group(2)} {m.group(1).lower()}"
    sport = activity_name.lower() if isinstance(activity_name, str) and activity_name else ""
    return f"{label} {sport}".strip()


def level_keys(config) -> list:
    return [l["key"] for l in levels_for(config)]


def is_custom(config) -> bool:
    """True if the activity sets its own list (even an invalid one)."""
    return isinstance(config, dict) and "levels" in config


def default_level(levels):
    """The first level that is not the learner level, else the first, else None."""
    for l in levels:
        if not l["learner"]:
            return l["key"]
    return levels[0]["key"] if levels else None
