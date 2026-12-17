from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, String, Text, UniqueConstraint, func, text
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db.base import int_pk
from app.core.db.session import Base


class Comment(Base):
  """Комментарий пользователя к статье."""
  __tablename__ = "comments"

  id: Mapped[int_pk]
  article_id: Mapped[int] = mapped_column(ForeignKey("articles.id", ondelete="CASCADE"))
  user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
  content: Mapped[str] = mapped_column(Text)

  created_at: Mapped[datetime] = mapped_column(
    DateTime(timezone=True),
    server_default=func.now(),
  )
  updated_at: Mapped[datetime | None] = mapped_column(
    DateTime(timezone=True),
    onupdate=func.now(),
  )
  is_approved: Mapped[bool] = mapped_column(default=False, server_default=text("False"))
  approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
  is_deleted: Mapped[bool] = mapped_column(default=False, server_default=text("false"))
  deletion_reason: Mapped[str | None] = mapped_column(String(500))


class CommentVote(Base):
  """Голос пользователя на комментарий: True — лайк, False — дизлайк."""
  __tablename__ = "comment_votes"

  id: Mapped[int_pk]
  comment_id: Mapped[int] = mapped_column(ForeignKey("comments.id", ondelete="CASCADE"))
  user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
  value: Mapped[bool]

  created_at: Mapped[datetime] = mapped_column(
    DateTime(timezone=True),
    server_default=func.now(),
  )

  __table_args__ = (
    UniqueConstraint("comment_id", "user_id", name="uq_comment_votes_comment_user"),
  )
