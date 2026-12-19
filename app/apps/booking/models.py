# app/apps/booking/models.py
from datetime import UTC, datetime
from enum import Enum
from sqlalchemy import DateTime, Enum as SQLEnum, String, Numeric, ForeignKey, func
from sqlalchemy.orm import Mapped, mapped_column, relationship
from decimal import Decimal

from app.core.db.base import int_pk
from app.core.db.session import Base

from typing import TYPE_CHECKING
if TYPE_CHECKING:
  from apps.users.models import User, Child
  from apps.services.models import UserService


class BookingStatus(str, Enum):
    PENDING = "pending"       # Забронировано клиентом, ждет подтверждения админа
    CONFIRMED = "confirmed"   # Подтверждено админом (или перенесено и подтверждено)
    COMPLETED = "completed"   # Занятие проведено (отметка админа)
    CANCELLED = "cancelled"   # Отменено (занятие возвращается на баланс)

class Booking(Base):
  __tablename__ = "bookings"

  id: Mapped[int_pk]
  user_service_id: Mapped[int] = mapped_column(
        ForeignKey("user_services.id", ondelete="CASCADE"),
    )

  # ребёнок, для которого занятие (выбирается при бронировании)
  child_id: Mapped[int | None] = mapped_column(ForeignKey("children.id"))

  # Дата и время, на которое клиент записался (админ может её поменять)
  scheduled_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))

  status: Mapped[BookingStatus] = mapped_column(
      SQLEnum(BookingStatus),
      default=BookingStatus.PENDING
  )

  # Опционально: комментарий клиента при записи или заметка админа при переносе
  notes: Mapped[str | None] = mapped_column(String(500), default=None)
  working_day_id: Mapped[int] = mapped_column(ForeignKey("working_days.id"))
  end_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))

  user_service: Mapped["UserService"] = relationship(back_populates="bookings", lazy="selectin")
  child: Mapped["Child"] = relationship(lazy="selectin")
