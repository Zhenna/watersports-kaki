import uuid
from sqlalchemy import Column, String, DateTime, ForeignKey, CheckConstraint, UniqueConstraint, func, text
from sqlalchemy.dialects.postgresql import UUID
from .base import Base


class SavedActivity(Base):
    """A signed-in member's recent conditions choice (services/recent.py). At most 5 per member; private to them.
    route and craft are "" when there is none, so the unique key works without NULLs."""
    __tablename__ = "saved_activities"
    __table_args__ = (
        UniqueConstraint("user_id", "activity", "spot", "trip", "route", "craft", name="uq_saved_activities_choice"),
        CheckConstraint("trip IN ('rec', 'exp')", name="ck_saved_activities_trip"),
    )

    id           = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4,
                          server_default=text("gen_random_uuid()"))
    user_id      = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    activity     = Column(String(30), nullable=False)
    spot         = Column(String(60), nullable=False)
    level        = Column(String(30), nullable=False)
    trip         = Column(String(3), nullable=False, default="rec", server_default="rec")
    route        = Column(String(80), nullable=False, default="", server_default="")
    craft        = Column(String(30), nullable=False, default="", server_default="")
    label        = Column(String(60), nullable=False)
    last_used_at = Column(DateTime(timezone=True), nullable=False, server_default=func.now())
