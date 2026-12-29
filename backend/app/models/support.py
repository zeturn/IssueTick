from sqlalchemy import Column, DateTime, ForeignKey, Integer, String, UniqueConstraint, func

from app.database import Base


class SupportTicketRef(Base):
    __tablename__ = "support_ticket_refs"
    __table_args__ = (
        UniqueConstraint("source", "request_id", name="uq_support_ticket_refs_source_request"),
    )

    id = Column(Integer, primary_key=True, autoincrement=True)
    source = Column(String(32), nullable=False, default="redesk", server_default="redesk")
    request_id = Column(String(64), nullable=False)
    ticket_id = Column(Integer, ForeignKey("tickets.id"), nullable=False, unique=True)
    followup_of = Column(Integer, ForeignKey("tickets.id"), nullable=True)
    created_at = Column(DateTime, server_default=func.now())


class SupportCommentRef(Base):
    __tablename__ = "support_comment_refs"

    id = Column(Integer, primary_key=True, autoincrement=True)
    source = Column(String(32), nullable=False, default="redesk", server_default="redesk")
    request_id = Column(String(64), nullable=False, unique=True)
    comment_id = Column(Integer, ForeignKey("comments.id"), nullable=False, unique=True)
    created_at = Column(DateTime, server_default=func.now())
