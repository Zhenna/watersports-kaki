import uuid
from sqlalchemy import (Column, String, Boolean, DateTime, SmallInteger, Text, ARRAY, Index, CheckConstraint,
                        func)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import relationship
from .base import Base
from services.profile import GENDERS, BIRTH_YEAR_MIN, BIRTH_YEAR_MAX

SPORTS = ["windsurf", "sup", "kayak", "wakesurf", "wakeboard", "diving", "kitesurfing",
          "foil", "other"]
LEVELS = ["never_tried", "beginner", "intermediate", "advanced"]


class User(Base):
    __tablename__ = "users"
    __table_args__ = (
        CheckConstraint("gender IS NULL OR gender IN (" + ", ".join(f"'{g}'" for g in GENDERS) + ")",
                        name="ck_users_gender"),
        CheckConstraint(f"birth_year IS NULL OR birth_year BETWEEN {BIRTH_YEAR_MIN} AND {BIRTH_YEAR_MAX}",
                        name="ck_users_birth_year"),
        CheckConstraint("account_status IN ('active', 'suspended')", name="ck_users_account_status"),
    )

    id               = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    phone            = Column(String(20), unique=True, nullable=True, index=True)
    email            = Column(String(200), nullable=True)
    display_name     = Column(String(50), nullable=False)
    signup_source    = Column(String(30), nullable=True)
    acquisition_product = Column(String(30), nullable=True)
    auth_user_id     = Column(UUID(as_uuid=True), unique=True, nullable=True)
    # Optional. Year only: others see an age band (services/profile.py), never the year. 18+ is confirmed separately.
    birth_year       = Column(SmallInteger, nullable=True)
    # Optional: woman | man | non_binary | prefer_not_to_say. Never shown next to a name.
    gender           = Column(String(20), nullable=True)
    # Legacy arrays: replaced by user_activity_profiles, dropped in the contract step.
    sports_doing     = Column(ARRAY(Text), nullable=False, default=[])
    sports_want_try  = Column(ARRAY(Text), nullable=False, default=[])
    levels           = Column(ARRAY(Text), nullable=False, default=[])
    preferred_spots  = Column(ARRAY(Text), nullable=False, default=[])
    preferred_times  = Column(ARRAY(Text), nullable=False, default=[])
    is_active        = Column(Boolean, nullable=False, default=True)
    # active | suspended. Checked on every protected request (services/accounts.may_use).
    account_status   = Column(String(20), nullable=False, default="active", server_default="active")
    status_changed_at = Column(DateTime(timezone=True), nullable=True)
    # The first-time form: "I'm 18 or older" and the terms, with the version agreed to.
    adult_confirmed_at = Column(DateTime(timezone=True), nullable=True)
    terms_accepted_at  = Column(DateTime(timezone=True), nullable=True)
    terms_version      = Column(String(20), nullable=True)
    created_at       = Column(DateTime(timezone=True), server_default=func.now())
    last_seen        = Column(DateTime(timezone=True), nullable=True)

    checkins         = relationship("Checkin", back_populates="user", lazy="dynamic")
    intents          = relationship("Intent", back_populates="user", lazy="dynamic")
    sessions_led     = relationship("ActivitySession",
                                    foreign_keys="ActivitySession.kaki_leader_id",
                                    back_populates="kaki_leader", lazy="dynamic")
    session_members  = relationship("SessionMember", back_populates="user", lazy="dynamic")
    water_profile    = relationship("WaterProfile", back_populates="user", uselist=False)
    milestones       = relationship("Milestone", back_populates="user", lazy="dynamic")
    activity_profiles = relationship("UserActivityProfile", back_populates="user",
                                     lazy="dynamic")
    availability     = relationship("UserAvailability", back_populates="user",
                                    lazy="dynamic")

    def __repr__(self):
        return f"<User {self.display_name}>"


Index("uq_users_email_lower", func.lower(User.email), unique=True)
