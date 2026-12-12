from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, String, Text, UniqueConstraint, func, text
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db.base import int_pk
from app.core.db.session import Base


class Review(Base):
  """Отзыв зарегистрированного пользователя о логопеде."""
  __tablename__ = "reviews"

  id: Mapped[int_pk]
  user_id: Mapped[int] = mapped_column(
    ForeignKey("users.id", ondelete="CASCADE"),
    unique=True,  # один отзыв на пользователя
  )
  rating: Mapped[int]  # 1–5, проверяется констрейнтом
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
  rejection_reason: Mapped[str | None] = mapped_column(String(500))
  
  __table_args__ = (
    CheckConstraint("rating >= 1 AND rating <= 5", name="ck_reviews_rating_range"),
  )


class ReviewVote(Base):
  """Голос пользователя на отзыв: True — лайк, False — дизлайк."""
  __tablename__ = "review_votes"

  id: Mapped[int_pk]
  review_id: Mapped[int] = mapped_column(ForeignKey("reviews.id", ondelete="CASCADE"))
  user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
  value: Mapped[bool]

  created_at: Mapped[datetime] = mapped_column(
    DateTime(timezone=True),
    server_default=func.now(),
  )

  __table_args__ = (
    UniqueConstraint("review_id", "user_id", name="uq_review_votes_review_user"),
  )
