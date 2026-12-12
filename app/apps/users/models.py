from datetime import datetime, UTC, date

from sqlalchemy import DateTime, ForeignKey, Integer, String, cast, extract, func
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.ext.hybrid import hybrid_property


from app.core.db.base import int_pk
from app.core.db.session import Base

from typing import TYPE_CHECKING
if TYPE_CHECKING:
  from apps.services.models import UserService

class User(Base):
  __tablename__ = "users"

  id: Mapped[int_pk]
  email: Mapped[str] = mapped_column(unique=True)
  hashed_password: Mapped[str]
  is_active: Mapped[bool] = mapped_column(default=True)
  name: Mapped[str]
  surname: Mapped[str]
  role: Mapped[str] = mapped_column(default="client") # "client" or "admin"

  services: Mapped[list["UserService"]] = relationship(back_populates="user",cascade="all, delete-orphan")
  children: Mapped[list["Child"]] = relationship(back_populates="parent")

class Child(Base):
  __tablename__ = "children"

  id: Mapped[int_pk]
  parent_id: Mapped[int] = mapped_column(ForeignKey("users.id")) 
  name: Mapped[str]
  surname: Mapped[str]
  birth_date: Mapped[date]
  
  parent: Mapped["User"] = relationship(back_populates="children")

  @hybrid_property
  def age(self) -> int:
      """Расчет возраста на стороне Python."""
      today = date.today()
      return today.year - self.birth_date.year - (
          (today.month, today.day) < (self.birth_date.month, self.birth_date.day)
      )

  @age.expression
  def age(cls):
      """Расчет возраста на стороне PostgreSQL."""
      # func.age(cls.birth_date) возвращает интервал, extract('year', ...) берет полные годы.
      # cast(..., Integer) нужен, так как extract в Postgres возвращает numeric/float.
      return cast(extract("year", func.age(cls.birth_date)), Integer)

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
