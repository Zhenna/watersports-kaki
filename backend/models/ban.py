import uuid
from sqlalchemy import Column, String, DateTime, CheckConstraint, UniqueConstraint, func, text
from sqlalchemy.dialects.postgresql import UUID
from .base import Base


class Ban(Base):
    """A ban, kept apart from reports so it outlasts them and the account. code = services.accounts.ban_code(google_id)."""
    __tablename__ = "bans"
    __table_args__ = (
        CheckConstraint("char_length(code) = 64", name="ck_bans_code"),
        UniqueConstraint("code", name="uq_bans_code"),
    )

    id        = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4,
                       server_default=text("gen_random_uuid()"))
    code      = Column(String(64), nullable=False)
    reason    = Column(String(200), nullable=False)
    banned_at = Column(DateTime(timezone=True), nullable=False, server_default=func.now())
    lifted_at = Column(DateTime(timezone=True), nullable=True)
