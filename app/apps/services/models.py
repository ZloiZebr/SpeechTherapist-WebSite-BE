import enum
from datetime import UTC, datetime

from sqlalchemy import Boolean, DateTime, String, Numeric, ForeignKey
from sqlalchemy.orm import Mapped, mapped_column, relationship
from decimal import Decimal

from app.core.db.base import int_pk
from app.core.db.session import Base

from typing import TYPE_CHECKING
if TYPE_CHECKING:
  from apps.users.models import User
  from apps.booking.models import Booking

#таблица с базовыми (настроенными администратором) оказываемыми услугамиы
class BaseService(Base):
    __tablename__ = "base_services"

    id: Mapped[int_pk]
    name: Mapped[str] = mapped_column(String(100))
    description: Mapped[str] = mapped_column(String(500))
    price: Mapped[Decimal] = mapped_column(Numeric(10, 2))
    time: Mapped[int]
    quantity: Mapped[int] = mapped_column(default=1)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)

    user_services: Mapped[list["UserService"]] = relationship(back_populates="service")


#сводная таблица с данными услуг клиентов(пользователей)
class UserService(Base):
    __tablename__ = "user_services"

    id: Mapped[int_pk]
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id")) #  id пользователя 
    service_id: Mapped[int] = mapped_column(ForeignKey("base_services.id")) #  id базовой оказываемой услуги
    purchased_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), 
        default=lambda: datetime.now(UTC)
    ) # дата заключения договора на оказание услуги
    fixed_price: Mapped[Decimal] = mapped_column(Numeric(10, 2))
    total_quantity: Mapped[int] = mapped_column(default=1) # для разовых услуг 1 по умолчанию, для абонементов устанавливается админом в базовых услугах
    remaining_quantity: Mapped[int] = mapped_column(default=1) # Доступный остаток (уменьшается при бронировании, возвращается при отмене)

    user: Mapped["User"] = relationship(back_populates="services")
    service: Mapped["BaseService"] = relationship(back_populates="user_services")
    bookings: Mapped[list["Booking"]] = relationship(back_populates="user_service")


