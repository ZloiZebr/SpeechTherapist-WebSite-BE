from datetime import UTC, datetime, timedelta
from typing import Annotated

from fastapi import APIRouter, HTTPException, Query, status
from sqlalchemy import select

from datetime import date, datetime, timedelta, timezone
from fastapi import Query
from app.apps.working_days.schemas import WorkingDaysBatchCreate, WorkingDayResponse, AvailabilityResponse, WorkingDayUpdate
from app.apps.booking.models import Booking, BookingStatus
from app.apps.services.models import BaseService
from .models import WorkingDay
from .utils import TZ, get_busy_intervals, get_free_intervals
from app.apps.users.dependencies import CurrentUserDep, CurrentAdminDep
from app.core.db.dependencies import AsyncSessionDep


router = APIRouter(
  prefix="/workingdays",
  tags=["working day"]
)
# ==========================================
# ЭНДПОИНТЫ ДЛЯ РАБОЧИХ ДНЕЙ
# ==========================================


# назначение нескольких рабочих дней с одинаковым расписанием
# защищенный эндпоинт (только админ)
@router.post("", status_code=status.HTTP_201_CREATED)
async def create_working_days(
  batch: WorkingDaysBatchCreate,
  db: AsyncSessionDep,
  _: CurrentAdminDep,
) -> list[WorkingDayResponse]:
  """
  Создает рабочие дни с одинаковыми часами и перерывом.
  """
  existing_dates = (await db.scalars(
    select(WorkingDay.date).where(WorkingDay.date.in_(batch.dates), WorkingDay.is_active)
  )).all()
  if existing_dates:
    raise HTTPException(
      status_code=status.HTTP_409_CONFLICT,
      detail=f"Уже назначены как рабочие: {', '.join(d.isoformat() for d in existing_dates)}",
    )

  created = []
  for day_date in sorted(batch.dates):
    new_day = WorkingDay(
      date=day_date,
      start_time=batch.start_time,
      end_time=batch.end_time,
      break_minutes=batch.break_minutes,
    )
    db.add(new_day)
    created.append(new_day)

  await db.commit()
  return created


# список рабочих дней
# публичный эндпоинт
@router.get("")
async def get_working_days(
  db: AsyncSessionDep,
) -> list[WorkingDayResponse]:
  """
  Возвращает активные рабочие дни с датой не раньше сегодняшней.
  """
  stmt = (
    select(WorkingDay)
    .where(
      WorkingDay.is_active,
      WorkingDay.date >= date.today(),
    )
    .order_by(WorkingDay.date)
  )
  working_days = (await db.scalars(stmt)).all()
  return list(working_days)


# правка конкретного рабочего дня
# защищенный эндпоинт (только админ)
@router.patch("/{working_day_id}")
async def update_working_day(
  working_day_id: int,
  day_update: WorkingDayUpdate,  # Optional-поля: start_time, end_time, break_minutes
  db: AsyncSessionDep,
  _: CurrentAdminDep,
) -> WorkingDayResponse:
  """
  Меняет часы или перерыв конкретного дня. Существующие брони не затрагиваются:
  если после правки бронь выходит за окно — её нужно перенести или отменить.
  """
  working_day_db = await db.get(WorkingDay, working_day_id)
  if working_day_db is None or not working_day_db.is_active:
    raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Рабочий день не найден")

  for field, value in day_update.model_dump(exclude_unset=True).items():
    setattr(working_day_db, field, value)

  if working_day_db.end_time <= working_day_db.start_time:
    raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="end_time должен быть позже start_time")

  await db.commit()
  await db.refresh(working_day_db)
  return working_day_db


# снятие рабочего дня
# защищенный эндпоинт (только админ)
@router.delete("/{working_day_id}")
async def delete_working_day(
  working_day_id: int,
  db: AsyncSessionDep,
  _: CurrentAdminDep,
) -> dict:
  """
  Деактивирует рабочий день. Если по дню есть активные брони — сначала их отменить.
  """
  active_booking = await db.scalar(
    select(Booking.id).where(
      Booking.working_day_id == working_day_id,
      Booking.status.in_([BookingStatus.PENDING, BookingStatus.CONFIRMED]),
    )
  )
  if active_booking is not None:
    raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="В этот день есть бронирования — сначала отмените их")

  working_day_db = await db.get(WorkingDay, working_day_id)
  if working_day_db is None:
    raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Рабочий день не найден")

  working_day_db.is_active = False
  await db.commit()
  return {"status": "success", "message": "Рабочий день снят"}

# доступное время для записи на услугу в конкретный день
# защищенный эндпоинт
@router.get("/{working_day_id}/availability")
async def get_availability(
  working_day_id: int,
  service_id: Annotated[int, Query()],
  db: AsyncSessionDep,
  _: CurrentUserDep,
) -> AvailabilityResponse:
  """
  Возвращает доступные времена начала занятия для выбранной услуги.
  Учитывает длительность услуги и перерыв после занятия.
  """
  working_day_db = await db.get(WorkingDay, working_day_id)
  if working_day_db is None or not working_day_db.is_active:
    raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Рабочий день не найден")

  base_service_db = await db.get(BaseService, service_id)
  if base_service_db is None or not base_service_db.is_active:
    raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Услуга не найдена или неактивна")

  duration = timedelta(minutes=base_service_db.quantity_minutes)
  occupied = duration + timedelta(minutes=working_day_db.break_minutes)

  busy = await get_busy_intervals(db, working_day_db)
  free = get_free_intervals(working_day_db, busy)

  step = timedelta(minutes=15)
  now = datetime.now(TZ)  # aware в зоне проекта — сравнение корректно

  available_starts = []
  for free_start, free_end in free:
    start = free_start
    while start + occupied <= free_end:
      if start >= now:
        available_starts.append(start.time())
      start += step

  return AvailabilityResponse(
    working_day_id=working_day_db.id,
    date=working_day_db.date,
    service_id=service_id,
    available_starts=available_starts,
  )