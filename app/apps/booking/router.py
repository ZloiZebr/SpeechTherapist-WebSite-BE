from datetime import UTC, datetime, timedelta
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.apps.booking.models import Booking, BookingStatus
from app.apps.booking.dependencies import GetOwnBookingDep, get_own_user_service
from app.apps.working_days.models import WorkingDay
from app.apps.working_days.utils import day_bounds, TZ
from app.apps.booking.schemas import (
  AdminBookingResponse,
  BookingCreate,
  BookingResponse,
  BookingStatusUpdate,
  BookingUpdate,
  BookingsFilterParams,
)
from app.apps.services.models import UserService
from app.apps.users.dependencies import CurrentUserDep, CurrentAdminDep
from app.core.db.dependencies import AsyncSessionDep
from app.apps.users.models import Child


router = APIRouter(
  prefix="/bookings",
  tags=["bookings"]
)

# ---------- Клиентские эндпоинты ----------

@router.post("", status_code=status.HTTP_201_CREATED)
async def create_booking(
  booking_create: BookingCreate,
  user: CurrentUserDep,
  db: AsyncSessionDep,
) -> BookingResponse:
  """
  Бронирует время в рабочем дне под выбранную услугу.
  Занимает интервал: занятие + перерыв после него.
  """
  user_service_db = await db.scalar(
    select(UserService)
    .options(selectinload(UserService.service))
    .where(
      UserService.user_id == user.id,
      UserService.service_id == booking_create.service_id,
      UserService.remaining_quantity > 0,
    )
    .order_by(UserService.purchased_at.desc())
  )
  if user_service_db is None:
    raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="У этой услуги нет абонемента с занятиями")

  # ребёнок, если указан, должен принадлежать текущему пользователю
  if booking_create.child_id is not None:
    child_db = await db.scalar(
      select(Child).where(
        Child.id == booking_create.child_id,
        Child.parent_id == user.id,
      )
    )
    if child_db is None:
      raise HTTPException(
        status_code=status.HTTP_400_BAD_REQUEST,
        detail="Ребёнок не найден у текущего пользователя",
      )

  working_day_db = await db.scalar(
    select(WorkingDay).where(
      WorkingDay.id == booking_create.working_day_id,
      WorkingDay.is_active,
    )
  )
  if working_day_db is None:
    raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Рабочий день не найден")

  day_start, day_end = day_bounds(working_day_db)
  break_duration = timedelta(minutes=working_day_db.break_minutes)

  # клиент прислал наивное локальное время — помечаем зоной проекта
  scheduled_at = (
    booking_create.scheduled_at.replace(tzinfo=TZ)
    if booking_create.scheduled_at.tzinfo is None
    else booking_create.scheduled_at.astimezone(TZ)
  )

  end_at = scheduled_at + timedelta(minutes=user_service_db.service.duration_minutes)

  if scheduled_at < day_start or end_at > day_end:
    raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Время вне рабочего дня или занятие не помещается")
  if scheduled_at < datetime.now(TZ):
    raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Нельзя бронировать прошедшее время")

  overlap = await db.scalar(
    select(Booking).where(
      Booking.working_day_id == working_day_db.id,
      Booking.status.in_([BookingStatus.PENDING, BookingStatus.CONFIRMED]),
      Booking.scheduled_at < end_at + break_duration,
      Booking.end_at + break_duration > scheduled_at,
    )
  )
  if overlap is not None:
    raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Это время уже занято")

  db_new_booking = Booking(
    user_service_id=user_service_db.id,
    working_day_id=working_day_db.id,
    scheduled_at=scheduled_at,
    end_at=end_at,
    child_id=booking_create.child_id,
    notes=booking_create.notes,
  )
  user_service_db.remaining_quantity -= 1
  db.add(db_new_booking)
  await db.commit()
  return db_new_booking


@router.get("/me")
async def get_my_bookings(
  filters: Annotated[BookingsFilterParams, Query()],
  user: CurrentUserDep,
  db: AsyncSessionDep,
) -> list[BookingResponse]:
  """
  Возвращает бронирования текущего пользователя с фильтрацией по статусу и датам.
  """
  stmt = (
    select(Booking)
    .join(UserService, Booking.user_service_id == UserService.id)
    .where(UserService.user_id == user.id)
    .order_by(Booking.scheduled_at)
  )
  if filters.status is not None:
    stmt = stmt.where(Booking.status == filters.status)
  if filters.scheduled_after is not None:
    stmt = stmt.where(Booking.scheduled_at >= filters.scheduled_after)
  if filters.scheduled_before is not None:
    stmt = stmt.where(Booking.scheduled_at <= filters.scheduled_before)

  bookings = (await db.scalars(stmt)).all()
  return list(bookings)


@router.get("/{booking_id}")
async def get_booking(
  booking: GetOwnBookingDep,
) -> BookingResponse:
  """Возвращает данные конкретного бронирования текущего пользователя."""
  return booking


@router.patch("/{booking_id}")
async def update_booking(
  booking_update: BookingUpdate,
  booking: GetOwnBookingDep,
  db: AsyncSessionDep,
) -> BookingResponse:
  """
  Переносит время занятия или меняет комментарий.
  Доступно только для броней в статусе pending.
  """
  if booking.status != BookingStatus.PENDING:
    raise HTTPException(
      status_code=status.HTTP_409_CONFLICT,
      detail="Переносить можно только брони в статусе pending",
    )

  if booking_update.scheduled_at is not None:
    working_day_db = await db.scalar(
      select(WorkingDay).where(
        WorkingDay.id == booking.working_day_id,
        WorkingDay.is_active,
      )
    )
    if working_day_db is None:
      raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Рабочий день не найден")

    day_start, day_end = day_bounds(working_day_db)
    break_duration = timedelta(minutes=working_day_db.break_minutes)

    new_scheduled_at = (
      booking_update.scheduled_at.replace(tzinfo=TZ)
      if booking_update.scheduled_at.tzinfo is None
      else booking_update.scheduled_at.astimezone(TZ)
    )
    new_end_at = new_scheduled_at + timedelta(minutes=booking.user_service.service.duration_minutes)

    if new_scheduled_at < day_start or new_end_at > day_end:
      raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Время вне рабочего дня или занятие не помещается")
    if new_scheduled_at < datetime.now(TZ):
      raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Нельзя переносить занятие в прошедшее время")

    overlap = await db.scalar(
      select(Booking).where(
        Booking.id != booking.id,
        Booking.working_day_id == working_day_db.id,
        Booking.status.in_([BookingStatus.PENDING, BookingStatus.CONFIRMED]),
        Booking.scheduled_at < new_end_at + break_duration,
        Booking.end_at + break_duration > new_scheduled_at,
      )
    )
    if overlap is not None:
      raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Это время уже занято")

    booking.scheduled_at = new_scheduled_at
    booking.end_at = new_end_at
  if booking_update.notes is not None:
    booking.notes = booking_update.notes

  await db.commit()
  return booking


@router.delete("/{booking_id}", status_code=status.HTTP_200_OK)
async def cancel_booking(
  booking: GetOwnBookingDep,
  db: AsyncSessionDep,
) -> dict:
  """
  Отменяет бронирование клиента не позднее чем за 24 часа до начала занятия.
  Занятие возвращается на баланс услуги.
  """
  if booking.status in (BookingStatus.COMPLETED, BookingStatus.CANCELLED):
    raise HTTPException(
      status_code=status.HTTP_409_CONFLICT,
      detail="Эту бронь уже нельзя отменить",
    )

  # приводим к зоне проекта — как в create_booking и update_booking
  scheduled_at = (
    booking.scheduled_at.replace(tzinfo=TZ)
    if booking.scheduled_at.tzinfo is None
    else booking.scheduled_at.astimezone(TZ)
  )

  if scheduled_at <= datetime.now(TZ) + timedelta(hours=24):
    raise HTTPException(
      status_code=status.HTTP_409_CONFLICT,
      detail="Отменить занятие можно не позднее чем за 24 часа до его начала",
    )

  booking.status = BookingStatus.CANCELLED
  # Возвращаем занятие на баланс — в той же транзакции, что и смена статуса
  booking.user_service.remaining_quantity += 1

  await db.commit()
  return {"detail": "Бронирование отменено, занятие возвращено на баланс"}

# ---------- Админские эндпоинты ----------

@router.get("", status_code=status.HTTP_200_OK)
async def get_all_bookings(
  filters: Annotated[BookingsFilterParams, Query()],
  admin: CurrentAdminDep,
  db: AsyncSessionDep,
) -> list[AdminBookingResponse]:
  """
  Возвращает все бронирования с данными пользователя, ребёнка и услуги.
  Доступно только администратору.
  """
  stmt = (
    select(Booking)
    .options(
      selectinload(Booking.user_service).selectinload(UserService.user),
      selectinload(Booking.user_service).selectinload(UserService.service),
      selectinload(Booking.child),
    )
    .order_by(Booking.scheduled_at)
  )
  if filters.status is not None:
    stmt = stmt.where(Booking.status == filters.status)
  if filters.scheduled_after is not None:
    stmt = stmt.where(Booking.scheduled_at >= filters.scheduled_after)
  if filters.scheduled_before is not None:
    stmt = stmt.where(Booking.scheduled_at <= filters.scheduled_before)

  bookings = (await db.scalars(stmt)).all()

  result = []
  for b in bookings:
    response = AdminBookingResponse.model_validate(b)
    response.user_name = f"{b.user_service.user.surname} {b.user_service.user.name}".strip()
    response.child_name = f"{b.child.surname} {b.child.name} ({b.child.age} г.)" if b.child else None
    response.service_name = b.user_service.service.name
    response.duration_minutes = b.user_service.service.duration_minutes
    result.append(response)
  return result


@router.patch("/{booking_id}/status")
async def change_booking_status(
  booking_id: int,
  status_update: BookingStatusUpdate,
  _: CurrentAdminDep,
  db: AsyncSessionDep,
) -> BookingResponse:
  """
  Меняет статус бронирования (подтверждение, отметка о проведении, отмена).
  Отмена админом тоже возвращает занятие на баланс.
  """
  booking = (
    await db.scalars(
      select(Booking)
      .options(
        selectinload(Booking.user_service).selectinload(UserService.service),
        selectinload(Booking.user_service).selectinload(UserService.user),
        selectinload(Booking.child),
      )
      .where(Booking.id == booking_id)
    )
  ).first()
  if booking is None:
    raise HTTPException(
      status_code=status.HTTP_404_NOT_FOUND,
      detail="Бронирование не найдено",
    )

  # Запрещаем бессмысленные переходы статусов
  allowed_transitions = {
    BookingStatus.PENDING: {BookingStatus.CONFIRMED, BookingStatus.CANCELLED},
    BookingStatus.CONFIRMED: {BookingStatus.COMPLETED, BookingStatus.CANCELLED},
    BookingStatus.COMPLETED: set(),
    BookingStatus.CANCELLED: set(),
  }
  if status_update.status not in allowed_transitions[booking.status]:
    raise HTTPException(
      status_code=status.HTTP_409_CONFLICT,
      detail=f"Недопустимый переход статуса {booking.status.value} -> {status_update.status.value}",
    )

  if status_update.status == BookingStatus.CANCELLED:
    booking.user_service.remaining_quantity += 1
    if status_update.reason:
      booking.notes = f"Отменено администратором: {status_update.reason}"

  booking.status = status_update.status
  await db.commit()
  return booking


@router.patch("/{booking_id}/reschedule")
async def admin_reschedule_booking(
  booking_id: int,
  booking_update: BookingUpdate,
  _: CurrentAdminDep,
  db: AsyncSessionDep,
) -> BookingResponse:
  """
  Переносит занятие админом. Рабочий день не меняется,
  поэтому перенос возможен только в пределах того же дня.
  Причина записывается в примечание.
  """
  booking = (
    await db.scalars(
      select(Booking)
      .options(
        selectinload(Booking.user_service).selectinload(UserService.service),
        selectinload(Booking.user_service).selectinload(UserService.user),
        selectinload(Booking.child),
      )
      .where(Booking.id == booking_id)
    )
  ).first()
  if booking is None:
    raise HTTPException(
      status_code=status.HTTP_404_NOT_FOUND,
      detail="Бронирование не найдено",
    )
  if booking.status not in (BookingStatus.PENDING, BookingStatus.CONFIRMED):
    raise HTTPException(
      status_code=status.HTTP_409_CONFLICT,
      detail="Переносить можно только активные брони",
    )

  working_day_db = await db.scalar(
    select(WorkingDay).where(
      WorkingDay.id == booking.working_day_id,
      WorkingDay.is_active,
    )
  )
  if working_day_db is None:
    raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Рабочий день не найден")

  day_start, day_end = day_bounds(working_day_db)
  break_duration = timedelta(minutes=working_day_db.break_minutes)

  new_scheduled_at = (
    booking_update.scheduled_at.replace(tzinfo=TZ)
    if booking_update.scheduled_at.tzinfo is None
    else booking_update.scheduled_at.astimezone(TZ)
  )
  new_end_at = new_scheduled_at + timedelta(minutes=booking.user_service.service.duration_minutes)

  if new_scheduled_at < day_start or new_end_at > day_end:
    raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Время вне рабочего дня или занятие не помещается")
  if new_scheduled_at < datetime.now(TZ):
    raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Нельзя переносить занятие в прошедшее время")

  overlap = await db.scalar(
    select(Booking).where(
      Booking.id != booking.id,
      Booking.working_day_id == working_day_db.id,
      Booking.status.in_([BookingStatus.PENDING, BookingStatus.CONFIRMED]),
      Booking.scheduled_at < new_end_at + break_duration,
      Booking.end_at + break_duration > new_scheduled_at,
    )
  )
  if overlap is not None:
    raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Это время уже занято")

  booking.scheduled_at = new_scheduled_at
  booking.end_at = new_end_at
  if booking_update.reason:
    booking.notes = f"Перенесено администратором: {booking_update.reason}"

  await db.commit()
  return booking
