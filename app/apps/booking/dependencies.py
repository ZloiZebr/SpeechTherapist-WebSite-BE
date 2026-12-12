from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.apps.booking.models import Booking, BookingStatus
from app.apps.booking.schemas import (
  BookingCreate,
  BookingResponse,
  BookingStatusUpdate,
  BookingUpdate,
  BookingsFilterParams,
)

from app.apps.services.models import UserService
from app.apps.users.dependencies import CurrentUserDep
from app.core.db.dependencies import AsyncSessionDep


async def get_own_user_service(
  user_service_id: int,
  user: CurrentUserDep,
  db: AsyncSessionDep,
) -> UserService:
  # Проверяет, что услуга существует и принадлежит текущему пользователю.
  user_service = await db.scalar(
    select(UserService).where(
      UserService.id == user_service_id,
      UserService.user_id == user.id,
    )
  )
  if user_service is None:
    raise HTTPException(
      status_code=status.HTTP_404_NOT_FOUND,
      detail="Услуга не найдена или не принадлежит вам",
    )
  return user_service

GetOwnUserServiceDep = Annotated[UserService, Depends(get_own_user_service)]

async def get_own_booking(
  booking_id: int,
  user: CurrentUserDep,
  db: AsyncSessionDep,
) -> Booking:
  # Бронь пользователя: ищем через join, чтобы нельзя было подставить чужой user_service_id
  stmt = (
    select(Booking)
    .options(
      selectinload(Booking.user_service)
      .selectinload(UserService.service)
    )
    .join(UserService, Booking.user_service_id == UserService.id)
    .where(Booking.id == booking_id, UserService.user_id == user.id)
  )
  booking = await db.scalar(stmt)
  if booking is None:
    raise HTTPException(
      status_code=status.HTTP_404_NOT_FOUND,
      detail="Бронирование не найдено",
    )
  return booking

GetOwnBookingDep = Annotated[Booking, Depends(get_own_booking)]