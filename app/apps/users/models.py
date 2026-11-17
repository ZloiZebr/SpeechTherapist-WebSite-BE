from datetime import datetime, UTC

from sqlalchemy import DateTime, ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.db.base import int_pk
from app.core.db.session import Base

from typing import TYPE_CHECKING
if TYPE_CHECKING:
  from apps.products.models import Product


class User(Base):
  __tablename__ = "users"

  id: Mapped[int_pk]
  email: Mapped[str] = mapped_column(unique=True)
  hashed_password: Mapped[str]
  is_active: Mapped[bool] = mapped_column(default=True)
  role: Mapped[str] = mapped_column(default="buyer") # "buyer" or "seller" or "admin"

  products: Mapped[list["Product"]] = relationship(back_populates="seller")


class RefreshSession(Base):
  __tablename__ = "refresh_sessions"

  id: Mapped[int_pk]
  user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
  jti: Mapped[str] = mapped_column(String(255), index=True) # Уникальный идентификатор токена # String(255) - необязательно, но так принято
  created_at: Mapped[datetime] = mapped_column(
    DateTime(timezone=True), # Если не используем timezone=True, то, например: сервер в Германии запишет 12:00, cервер в Японии запишет 20:00, хотя событие произошло одновременно. С timezone=True всё всегда приводится к единому стандарту UTC.
    default=lambda: datetime.now(UTC)
  )

# id    user_id         jti                                    created_at
# 1     5               qeqweq-qweewq-231321qew-ewq21          2025-01-02T14:45
# 2     12              dabuiu-qweewq-231321qew-ewq21          2025-01-02T14:45
