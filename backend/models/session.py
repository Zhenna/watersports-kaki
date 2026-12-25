"""Group sessions (Phase 2A v5). The rules live in services/sessions; these are the tables only.

Built by migration f6a2c8e4b071. Times are stored as instants and shown in Singapore time.
"""
import uuid
from sqlalchemy import (Column, String, Boolean, DateTime, ForeignKey, Integer, SmallInteger, BigInteger,
                        Identity, Text, UniqueConstraint, func, text)
from sqlalchemy.dialects.postgresql import UUID, JSONB
from sqlalchemy.orm import relationship
from .base import Base


class ActivitySession(Base):
    """One group session: recreational, or an expedition on one of the spot's routes."""
    __tablename__ = "activity_sessions"

    id               = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4,
                              server_default=text("gen_random_uuid()"))
    activity_id      = Column(UUID(as_uuid=True), ForeignKey("activities.id", ondelete="RESTRICT"), nullable=False)
    spot_id          = Column(UUID(as_uuid=True), ForeignKey("spots.id", ondelete="RESTRICT"), nullable=False)
    operator_id      = Column(UUID(as_uuid=True), ForeignKey("operators.id", ondelete="RESTRICT"), nullable=True)
    created_by       = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    organiser_id     = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    kind             = Column(String(20), nullable=False)               # recreational | expedition
    route_slug       = Column(String(60), nullable=True)                # expeditions only
    starts_at        = Column(DateTime(timezone=True), nullable=False)
    ends_at          = Column(DateTime(timezone=True), nullable=False)
    visibility       = Column(String(20), nullable=False, default="public")   # public | invite_only
    women_only       = Column(Boolean, nullable=False, default=False)
    min_size         = Column(SmallInteger, nullable=False)
    max_size         = Column(SmallInteger, nullable=False)
    level_required   = Column(String(30), nullable=True)
    rules_snapshot   = Column(JSONB, nullable=False, default=dict)
    registration_open = Column(Boolean, nullable=False, default=True)
    roster_locked_at = Column(DateTime(timezone=True), nullable=True)   # the first I'm going; never cleared
    guide_booked_at  = Column(DateTime(timezone=True), nullable=True)
    guide_booked_by  = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    stage            = Column(String(20), nullable=False, default="open")     # open | didnt_form | cancelled | completed
    cutoff_done_at   = Column(DateTime(timezone=True), nullable=True)
    stage_changed_at = Column(DateTime(timezone=True), nullable=True)
    schedule_version = Column(Integer, nullable=False, default=1)
    roster_version   = Column(Integer, nullable=False, default=1)
    invite_token     = Column(String(64), nullable=False, unique=True)
    created_at       = Column(DateTime(timezone=True), nullable=False, server_default=func.now())
    updated_at       = Column(DateTime(timezone=True), nullable=False, server_default=func.now())

    operator = relationship("Operator", back_populates="sessions")
    members  = relationship("SessionMember", back_populates="session", lazy="dynamic")

    def __repr__(self):
        return f"<ActivitySession {self.kind} {self.starts_at} [{self.stage}]>"


class SessionMember(Base):
    """One person in one session. state: joined, going, out, left, removed (before the lock) or dropped (cut-off)."""
    __tablename__ = "session_members"
    __table_args__ = (UniqueConstraint("session_id", "user_id", name="uq_session_members_once"),)

    id              = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4,
                             server_default=text("gen_random_uuid()"))
    session_id      = Column(UUID(as_uuid=True), ForeignKey("activity_sessions.id", ondelete="CASCADE"), nullable=False)
    user_id         = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    state           = Column(String(20), nullable=False, default="joined")
    level_statement = Column(String(30), nullable=True)
    sit_on_top_ok   = Column(Boolean, nullable=True)
    level_stated_at = Column(DateTime(timezone=True), nullable=True)
    is_lead         = Column(Boolean, nullable=False, default=False)
    is_sweep        = Column(Boolean, nullable=False, default=False)      # expeditions; never the Lead
    checks_with_operator = Column(Boolean, nullable=False, default=False)
    up_for_food     = Column(Boolean, nullable=False, default=False)      # members see only the count
    join_route      = Column(String(20), nullable=False, default="listing")
    invited_by      = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    invite_token    = Column(String(64), nullable=True)      # this member's own invite link (unique when set)
    joined_at       = Column(DateTime(timezone=True), nullable=False, server_default=func.now())
    answered_at     = Column(DateTime(timezone=True), nullable=True)
    left_at         = Column(DateTime(timezone=True), nullable=True)

    session = relationship("ActivitySession", back_populates="members")
    user    = relationship("User", back_populates="session_members", foreign_keys=[user_id])


class SessionCode(Base):
    """Every code ever issued. A reschedule marks the old one rescheduled and points it at the new one."""
    __tablename__ = "session_codes"

    code        = Column(String(30), primary_key=True)
    session_id  = Column(UUID(as_uuid=True), ForeignKey("activity_sessions.id", ondelete="CASCADE"), nullable=False)
    status      = Column(String(20), nullable=False, default="current")   # current | rescheduled
    replaced_by = Column(String(30), ForeignKey("session_codes.code", ondelete="SET NULL"), nullable=True)
    starts_at   = Column(DateTime(timezone=True), nullable=False)
    created_at  = Column(DateTime(timezone=True), nullable=False, server_default=func.now())
    retired_at  = Column(DateTime(timezone=True), nullable=True)


class SessionEvent(Base):
    __tablename__ = "session_events"

    id         = Column(BigInteger, Identity(), primary_key=True)
    session_id = Column(UUID(as_uuid=True), ForeignKey("activity_sessions.id", ondelete="CASCADE"), nullable=False)
    actor_id   = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    subject_id = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    kind       = Column(String(40), nullable=False)
    detail     = Column(JSONB, nullable=False, default=dict)
    at         = Column(DateTime(timezone=True), nullable=False, server_default=func.now())


class SessionInvitation(Base):
    __tablename__ = "session_invitations"
    __table_args__ = (UniqueConstraint("session_id", "recipient_id", name="uq_invitations_once"),)

    id           = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4,
                          server_default=text("gen_random_uuid()"))
    session_id   = Column(UUID(as_uuid=True), ForeignKey("activity_sessions.id", ondelete="CASCADE"), nullable=False)
    recipient_id = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    invited_by   = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    expires_at   = Column(DateTime(timezone=True), nullable=False)
    revoked_at   = Column(DateTime(timezone=True), nullable=True)
    created_at   = Column(DateTime(timezone=True), nullable=False, server_default=func.now())


class KakiRemoval(Base):
    __tablename__ = "kaki_removals"

    remover_id = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    removed_id = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    created_at = Column(DateTime(timezone=True), nullable=False, server_default=func.now())


class UserBlock(Base):
    __tablename__ = "user_blocks"

    blocker_id = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    blocked_id = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    created_at = Column(DateTime(timezone=True), nullable=False, server_default=func.now())


class EmailOutbox(Base):
    __tablename__ = "email_outbox"

    id           = Column(BigInteger, Identity(), primary_key=True)
    kind         = Column(String(40), nullable=False)
    recipient_id = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    session_id   = Column(UUID(as_uuid=True), ForeignKey("activity_sessions.id", ondelete="CASCADE"), nullable=True)
    dedupe_key   = Column(String(200), nullable=False, unique=True)
    payload      = Column(JSONB, nullable=False, default=dict)
    attempts     = Column(SmallInteger, nullable=False, default=0)
    last_error   = Column(String(500), nullable=True)
    send_after   = Column(DateTime(timezone=True), nullable=False, server_default=func.now())
    urgency      = Column(String(10), nullable=False, server_default="info")   # action, alert or info
    respond_by   = Column(DateTime(timezone=True), nullable=True)              # action: skip if sent after this
    sent_at      = Column(DateTime(timezone=True), nullable=True)
    cancelled_at = Column(DateTime(timezone=True), nullable=True)
    created_at   = Column(DateTime(timezone=True), nullable=False, server_default=func.now())


class OperatorRule(Base):
    """An operator's group size for a sport, spot and trip type. WSK never goes below 2 whatever this says."""
    __tablename__ = "operator_rules"
    __table_args__ = (UniqueConstraint("operator_id", "activity_id", "spot_id", "kind", name="uq_operator_rules_one"),)

    id          = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4,
                         server_default=text("gen_random_uuid()"))
    operator_id = Column(UUID(as_uuid=True), ForeignKey("operators.id", ondelete="CASCADE"), nullable=False)
    activity_id = Column(UUID(as_uuid=True), ForeignKey("activities.id", ondelete="CASCADE"), nullable=False)
    spot_id     = Column(UUID(as_uuid=True), ForeignKey("spots.id", ondelete="CASCADE"), nullable=False)
    kind        = Column(String(20), nullable=False)
    min_size    = Column(SmallInteger, nullable=True)
    max_size    = Column(SmallInteger, nullable=False)
    version     = Column(Integer, nullable=False, default=1)
    notes       = Column(Text, nullable=True)
    updated_at  = Column(DateTime(timezone=True), nullable=False, server_default=func.now())


class Report(Base):
    """A member's report of another member or of a group. The person reported is never told."""
    __tablename__ = "reports"

    id           = Column(BigInteger, Identity(), primary_key=True)
    reporter_id  = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    subject_id   = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    session_id   = Column(UUID(as_uuid=True), ForeignKey("activity_sessions.id", ondelete="SET NULL"), nullable=True)
    reason       = Column(String(20), nullable=False)    # unsafe, harassment, not_who_they_say, money, other
    note         = Column(String(1000), nullable=True)
    also_blocked = Column(Boolean, nullable=False, server_default="false")
    status       = Column(String(10), nullable=False, server_default="open")   # open, handled
    created_at   = Column(DateTime(timezone=True), nullable=False, server_default=func.now())
    emailed_at   = Column(DateTime(timezone=True), nullable=True)
    handled_at   = Column(DateTime(timezone=True), nullable=True)
    handled_note = Column(String(500), nullable=True)
