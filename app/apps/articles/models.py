from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import DateTime, ForeignKey, String, Text, UniqueConstraint, func, text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.db.base import int_pk
from app.core.db.session import Base

if TYPE_CHECKING:
  from apps.users.models import User
  from apps.media.models import MediaItem


class Article(Base):
  __tablename__ = "articles"

  id: Mapped[int_pk]
  slug: Mapped[str] = mapped_column(String(255), unique=True, index=True)
  title: Mapped[str] = mapped_column(String(255))
  summary: Mapped[str | None] = mapped_column(String(500))
  content: Mapped[str] = mapped_column(Text)
  cover_image_url: Mapped[str | None] = mapped_column(String(500))
  is_published: Mapped[bool] = mapped_column(default=False)
  views_count: Mapped[int] = mapped_column(default=0, server_default=text("0"))
  published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

  author_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
  author: Mapped["User"] = relationship(back_populates="articles")

  created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
  updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())

  media: Mapped[list["MediaItem"]] = relationship(back_populates="article")

class ArticleLike(Base):
  """Лайк статьи пользователем. Один пользователь — один лайк на статью."""
  __tablename__ = "article_likes"

  id: Mapped[int_pk]
  article_id: Mapped[int] = mapped_column(ForeignKey("articles.id", ondelete="CASCADE"))
  user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
  created_at: Mapped[datetime] = mapped_column(
    DateTime(timezone=True),
    server_default=func.now(),
  )

  __table_args__ = (
    UniqueConstraint("article_id", "user_id", name="uq_article_likes_article_user"),
  )