from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import DateTime, ForeignKey, String, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.db.base import int_pk
from app.core.db.session import Base

if TYPE_CHECKING:
    from apps.articles.models import Article
    from apps.users.models import User


class MediaItem(Base):
    __tablename__ = "media_items"

    id: Mapped[int_pk]
    # carousel | article | gallery_photo | gallery_video
    section: Mapped[str] = mapped_column(String(50), index=True)
    # photo | video
    media_type: Mapped[str] = mapped_column(String(10))
    url: Mapped[str] = mapped_column(String(500))
    title: Mapped[str | None] = mapped_column(String(255))
    # заполняется только для section="article"
    article_id: Mapped[int | None] = mapped_column(
        ForeignKey("articles.id", ondelete="CASCADE"),
        nullable=True,
    )
    uploaded_by_id: Mapped[int] = mapped_column(ForeignKey("users.id"))

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    article: Mapped["Article | None"] = relationship(back_populates="media")
    uploaded_by: Mapped["User"] = relationship()
