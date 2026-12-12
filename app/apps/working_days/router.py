from datetime import UTC, datetime, timedelta
from typing import Annotated

from fastapi import APIRouter, HTTPException, Query, status
from sqlalchemy import select

from datetime import date, datetime, timedelta, timezone
from fastapi import Query
from app.apps.working_days.schemas import AvailableDayResponse, WorkingDaysBatchCreate, WorkingDayResponse, AvailabilityResponse, WorkingDayUpdate
from app.apps.booking.models import Booking, BookingStatus
from app.apps.services.models import BaseService
from .models import WorkingDay
from .utils import TZ, day_has_active_bookings, day_has_bookings, day_is_future, get_busy_intervals, get_free_intervals,day_bounds
from app.apps.users.dependencies import CurrentUserDep, CurrentAdminDep
from app.core.db.dependencies import AsyncSessionDep
from app.core.config import settings

router = APIRouter(
  prefix="/workingdays",
  tags=["working day"]
)
# ==========================================
# ЭНДПОИНТЫ ДЛЯ РАБОЧИХ ДНЕЙ
# ==========================================

@router.get("/available", response_model=list[AvailableDayResponse])
async def get_available_days(
  _: CurrentUserDep,
  db: AsyncSessionDep,
) -> list[AvailableDayResponse]:
  """
  Дни, доступные для записи: активные, не прошедшие.
  Без слотов — слоты клиент запрашивает отдельно по availability.
  """
  now = datetime.now(TZ)
  result = await db.scalars(
    select(WorkingDay)
    .where(
      WorkingDay.is_active == True,
      WorkingDay.date >= now.date(),
    )
    .order_by(WorkingDay.date)
  )
  return [AvailableDayResponse.model_validate(day, from_attributes=True) for day in result]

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


# список рабочих дней с фильтром
@router.get("/", response_model=list[WorkingDayResponse])
async def get_working_days(
  _: CurrentAdminDep,
  db: AsyncSessionDep,
  is_active: bool | None = None
) -> list[WorkingDayResponse]:
  """
  Список рабочих дней. По умолчанию — все, включая неактивные.
  Фильтр is_active=true — только активные, is_active=false — только неактивные.
  """
  query = select(WorkingDay).order_by(WorkingDay.date)

  if is_active is not None:
    query = query.where(WorkingDay.is_active == is_active)

  result = await db.scalars(query)
  return [WorkingDayResponse.model_validate(day, from_attributes=True) for day in result]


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

  duration = timedelta(minutes=base_service_db.duration_minutes)
  occupied = duration + timedelta(minutes=working_day_db.break_minutes)

  busy = await get_busy_intervals(db, working_day_db)
  free = get_free_intervals(working_day_db, busy)

  step = timedelta(minutes=settings.SLOT_STEP_MINUTES)
  now = datetime.now(TZ)

  # перерыв обязан влезать до начала следующего занятия,
  # но после последнего занятия дня может выходить за конец рабочего дня
  _, day_end = day_bounds(working_day_db)

  available_starts = []
  for free_start, free_end in free:
    required = duration if free_end == day_end else occupied
    start = free_start
    while start + required <= free_end:
      if start >= now:
        available_starts.append(start.time())
      start += step

  return AvailabilityResponse(
    working_day_id=working_day_db.id,
    date=working_day_db.date,
    service_id=service_id,
    available_starts=available_starts,
  )

@router.delete("/{day_id}", status_code=status.HTTP_200_OK)
async def delete_working_day(
  day_id: int,
  _: CurrentAdminDep,
  db: AsyncSessionDep,
) -> dict:
  """
Удаляет рабочий день, созданный по ошибке.

Удалить можно только будущий день без единой брони за всю историю.
Дни с любыми бронями (включая отменённые) не удаляются — для них
используется деактивация: PATCH /{day_id}/deactivate.
Прошедшие и текущие дни не удаляются — они остаются в истории.
"""
  working_day_db = await db.scalar(
    select(WorkingDay).where(WorkingDay.id == day_id)
  )
  if working_day_db is None:
    raise HTTPException(
      status_code=status.HTTP_404_NOT_FOUND,
      detail="Рабочий день не найден",
    )

  if not day_is_future(working_day_db):
    raise HTTPException(
      status_code=status.HTTP_409_CONFLICT,
      detail="Прошедшие и текущие дни удалять нельзя — они остаются в истории",
    )

  if await day_has_bookings(db, working_day_db):
    raise HTTPException(
      status_code=status.HTTP_409_CONFLICT,
      detail="На этот день есть бронирования. Сначала перенесите или отмените брони, затем удалите день",
    )

  await db.delete(working_day_db)
  await db.commit()
  return {"detail": "Рабочий день удалён"}

@router.patch("/{day_id}/deactivate", status_code=status.HTTP_200_OK)
async def deactivate_working_day(
  day_id: int,
  _: CurrentAdminDep,
  db: AsyncSessionDep,
) -> dict:
  """
  Деактивирует рабочий день: он перестаёт показываться в availability
  и в списках для клиентов, но остаётся в базе вместе с историей броней.
  Перед деактивацией активные брони дня нужно отменить.
  """
  working_day_db = await db.scalar(
    select(WorkingDay).where(WorkingDay.id == day_id)
  )
  if working_day_db is None:
    raise HTTPException(
      status_code=status.HTTP_404_NOT_FOUND,
      detail="Рабочий день не найден",
    )

  if not working_day_db.is_active:
    raise HTTPException(
      status_code=status.HTTP_409_CONFLICT,
      detail="День уже неактивен",
    )

  if await day_has_active_bookings(db, working_day_db):
    raise HTTPException(
      status_code=status.HTTP_409_CONFLICT,
      detail="На этот день есть активные бронирования. Сначала отмените их, затем деактивируйте день",
    )

  working_day_db.is_active = False
  await db.commit()
  return {"detail": "Рабочий день деактивирован"}

@router.patch("/{day_id}/activate", status_code=status.HTTP_200_OK)
async def activate_working_day(
  day_id: int,
  _: CurrentAdminDep,
  db: AsyncSessionDep,
) -> dict:
  working_day_db = await db.scalar(
    select(WorkingDay).where(WorkingDay.id == day_id)
  )
  if working_day_db is None:
    raise HTTPException(
      status_code=status.HTTP_404_NOT_FOUND,
      detail="Рабочий день не найден",
    )

  if working_day_db.is_active:
    raise HTTPException(
      status_code=status.HTTP_409_CONFLICT,
      detail="День уже активен",
    )

  working_day_db.is_active = True
  await db.commit()
  return {"detail": "Рабочий день активирован"}

