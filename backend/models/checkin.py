"""A check-in on the day of a session (Phase 2A v5): one per member per session, a time and nothing else."""
import uuid
from sqlalchemy import Column, DateTime, ForeignKey, UniqueConstraint, func, text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import relationship
from .base import Base


class Checkin(Base):
    __tablename__ = "checkins"
    __table_args__ = (UniqueConstraint("session_id", "user_id", name="uq_checkins_once"),)

    id            = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4,
                           server_default=text("gen_random_uuid()"))
    session_id    = Column(UUID(as_uuid=True), ForeignKey("activity_sessions.id", ondelete="CASCADE"), nullable=False)
    user_id       = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    checked_in_at = Column(DateTime(timezone=True), nullable=False, server_default=func.now())

    user = relationship("User", back_populates="checkins")

    def __repr__(self):
        return f"<Checkin session={self.session_id} user={self.user_id}>"
