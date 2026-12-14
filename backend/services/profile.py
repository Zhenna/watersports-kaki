"""Profile fields for Phase 2: gender and year of birth. Pure functions, no database.

Both fields are optional. Gender is used only for gender-restricted groups and for a group's counts; year of birth only
for age-range groups and age bands. Neither is ever shown next to a person's name: others see an age band at most.
"""
from __future__ import annotations

GENDERS = ("woman", "man", "non_binary", "prefer_not_to_say")
GENDER_LABELS = {"woman": "Woman", "man": "Man", "non_binary": "Non-binary", "prefer_not_to_say": "Prefer not to say"}

# The database accepts any year in this range. Being 18 or older is a separate confirmation at sign-up: a year alone
# can't prove it.
BIRTH_YEAR_MIN, BIRTH_YEAR_MAX = 1900, 2100
ADULT_AGE = 18

# What older free-text values may say, and what they become. Anything else stops the migration so a person can look.
_GENDER_ALIASES = {
    "woman": "woman", "women": "woman", "female": "woman", "f": "woman",
    "man": "man", "men": "man", "male": "man", "m": "man",
    "non_binary": "non_binary", "non-binary": "non_binary", "nonbinary": "non_binary", "non binary": "non_binary",
    "prefer_not_to_say": "prefer_not_to_say", "prefer not to say": "prefer_not_to_say",
    "rather not say": "prefer_not_to_say", "not stated": "prefer_not_to_say",
}


def normalise_gender(value: str | None) -> str | None:
    """One of GENDERS, or None for no answer. Raises ValueError for a value it can't map."""
    if value is None:
        return None
    key = " ".join(str(value).strip().lower().split())
    if key == "":
        return None
    if key in _GENDER_ALIASES:
        return _GENDER_ALIASES[key]
    raise ValueError(f"Unknown gender value: {value!r}")


def birth_year_allowed(year: int, this_year: int) -> bool:
    """A year someone could give at sign-up: in range, and 18 or more years ago."""
    return BIRTH_YEAR_MIN <= year <= this_year - ADULT_AGE


def age_in(birth_year: int | None, year: int) -> int | None:
    """Age reached during `year`: the same all year, so a group's age range doesn't change on someone's birthday."""
    if birth_year is None:
        return None
    return year - birth_year


def age_band(birth_year: int | None, year: int) -> str | None:
    """'Under 20', '20s', '30s' ... for others to see. None when not given."""
    age = age_in(birth_year, year)
    if age is None or age < ADULT_AGE:
        return None
    if age < 20:
        return "Under 20"
    return f"{(age // 10) * 10}s"
