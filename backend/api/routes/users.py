from fastapi import APIRouter
from pydantic import BaseModel, field_validator
from typing import Literal, Optional
from datetime import date, datetime

from services.profile import birth_year_allowed
from uuid import UUID


class UserCreate(BaseModel):
    phone: str
    display_name: str
    sports: list[str]
    levels: list[str]
    birth_year: Optional[int] = None
    gender: Optional[Literal["woman", "man", "non_binary", "prefer_not_to_say"]] = None
    contact_whatsapp: Optional[str] = None
    contact_instagram: Optional[str] = None
    contact_email: Optional[str] = None

    @field_validator("sports")
    @classmethod
    def valid_sports(cls, v):
        allowed = {"windsurf", "wakesurf", "wakeboard", "sup", "kayak", "diving"}
        for s in v:
            if s not in allowed:
                raise ValueError(f"Unknown sport: {s}. Allowed: {allowed}")
        return v

    @field_validator("levels")
    @classmethod
    def valid_levels(cls, v):
        allowed = {"beginner", "intermediate", "advanced"}
        for l in v:
            if l not in allowed:
                raise ValueError(f"Unknown level: {l}. Allowed: {allowed}")
        return v

    @field_validator("birth_year")
    @classmethod
    def valid_birth_year(cls, v):
        if v is not None and not birth_year_allowed(v, date.today().year):
            raise ValueError("Year of birth must be at least 18 years ago.")
        return v


class UserPublic(BaseModel):
    """
    Before mutual follow.
    Shows: display name, sports, levels, check-in count, member since.
    Never gender or year of birth: groups show counts and age bands only.
    Hides: spots, check-in times, contact details.
    """
    id: UUID
    display_name: str
    sports: list[str]
    levels: list[str]
    created_at: datetime
    checkin_count: int = 0

    model_config = {"from_attributes": True}


class UserMutual(UserPublic):
    """
    After mutual follow.
    Adds: spot names in check-in history, weekday/weekend time label.
    show_checkin_date tells the frontend whether exact dates are available.
    Contact details still not revealed — require explicit share action.
    """
    show_checkin_date: bool = False


class UserPrivacyUpdate(BaseModel):
    """User updating their own privacy settings. All fields optional."""
    show_checkin_date: Optional[bool] = None


class ContactShareRequest(BaseModel):
    """
    Explicit one-way contact share — always voluntary, always after mutual follow.
    Owner decides which fields to share. Recipient sees only what was shared.
    """
    to_user_id: UUID
    share_whatsapp: bool = False
    share_instagram: bool = False
    share_email: bool = False


# No user endpoints yet. This empty router keeps main.py importable until they exist.
router = APIRouter()
