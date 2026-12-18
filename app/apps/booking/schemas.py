from datetime import datetime

from fastapi import Query
from pydantic import BaseModel, Field, ConfigDict
from typing import Annotated, Literal

from app.apps.booking.models import BookingStatus


class BookingCreate(BaseModel):
    """
    Модель для записи клиента на занятие по имеющейся у него услуге.
    """
    service_id: Annotated[int, Field(description="ID базовой услуги")]
    working_day_id: Annotated[int, Field(description="ID рабочего дня")]
    scheduled_at: Annotated[datetime, Field(description="Начало занятия")]
    child_id: Annotated[int | None, Field(
        default=None,
        description="ID ребёнка, для которого занятие (если детей несколько)"
    )]
    notes: Annotated[str | None, Field(
        default=None,
        max_length=500,
        description="Комментарий клиента или данные ребёнка, если он не выбран из списка"
    )]

    model_config = ConfigDict(from_attributes=True)


class BookingUpdate(BaseModel):
    """
    Модель для переноса занятия клиентом (доступна, пока статус pending)
    и переноса админом с причиной.
    """
    scheduled_at: Annotated[datetime | None, Field(
        default=None,
        description="Новые дата и время занятия (только будущее время)"
    )]
    notes: Annotated[str | None, Field(
        default=None,
        max_length=500,
        description="Обновлённый комментарий клиента (опционально)"
    )]
    reason: str | None = Field(
        default=None,
        max_length=500,
        description="Причина переноса (заполняет администратор)",
    )

    model_config = ConfigDict(from_attributes=True)


class BookingStatusUpdate(BaseModel):
    """
    Модель для смены статуса бронирования администратором.
    """
    status: Annotated[BookingStatus, Field(
        description="Новый статус: pending, confirmed, completed или cancelled"
    )]
    reason: str | None = None  # пометка причины при отмене

    model_config = ConfigDict(from_attributes=True)


class BookingResponse(BaseModel):
    """
    Модель для ответа с данными бронирования.
    """
    id: Annotated[int, Field(description="Уникальный идентификатор бронирования")]
    user_service_id: Annotated[int, Field(description="Идентификатор услуги пользователя")]
    scheduled_at: Annotated[datetime, Field(description="Дата и время занятия")]
    status: Annotated[BookingStatus, Field(description="Статус бронирования")]
    notes: Annotated[str | None, Field(description="Комментарий/заметка")]
    end_at: Annotated[datetime, Field(description="Окончание занятия")]
    child_id: Annotated[int | None, Field(
        default=None,
        description="ID ребёнка, для которого занятие (null, если ребёнок указан в примечании)"
    )]

    model_config = ConfigDict(from_attributes=True)


class BookingsFilterParams(BaseModel):
    status: Annotated[
        BookingStatus | None,
        Query(description="Фильтр по статусу: pending, confirmed, completed, cancelled")
    ] = None
    scheduled_after: Annotated[
        datetime | None,
        Query(description="Занятия начиная с этой даты и времени")
    ] = None
    scheduled_before: Annotated[
        datetime | None,
        Query(description="Занятия до этой даты и времени")
    ] = None

class AdminBookingResponse(BookingResponse):
  """Ответ для админа: бронь + денормализованные имена."""
  user_name: str | None = None
  child_name: str | None = None
  service_name: str | None = None
  duration_minutes: int | None = None