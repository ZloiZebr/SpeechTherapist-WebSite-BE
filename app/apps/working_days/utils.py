from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy import exists, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.apps.booking.models import Booking, BookingStatus
from app.core.config import settings
from .models import WorkingDay

TZ = ZoneInfo(settings.PROJECT_TIMEZONE)


def day_bounds(working_day: WorkingDay) -> tuple[datetime, datetime]:
  """
  Границы рабочего дня как aware-даты в зоне проекта.
  """
  start = datetime.combine(working_day.date, working_day.start_time, tzinfo=TZ)
  end = datetime.combine(working_day.date, working_day.end_time, tzinfo=TZ)
  return start, end


async def get_busy_intervals(db: AsyncSession, working_day: WorkingDay) -> list[tuple[datetime, datetime]]:
  """
  Занятые интервалы дня — активные брони + перерыв после каждой.
  """
  bookings = (await db.scalars(
    select(Booking).where(
      Booking.working_day_id == working_day.id,
      Booking.status.in_([BookingStatus.PENDING, BookingStatus.CONFIRMED]),
    )
  )).all()

  return sorted(
    [
      (
        b.scheduled_at.astimezone(TZ),
        b.end_at.astimezone(TZ) + timedelta(minutes=working_day.break_minutes),
      )
      for b in bookings
    ],
    key=lambda interval: interval[0],
  )

def get_free_intervals(
  working_day: WorkingDay,
  busy: list[tuple[datetime, datetime]],
) -> list[tuple[datetime, datetime]]:
  """
  Свободные интервалы = рабочее окно минус занятые интервалы.
  """
  day_start, day_end = day_bounds(working_day)

  free = []
  current = day_start
  for busy_start, busy_end in busy:
    if busy_start > current:
      free.append((current, busy_start))
    current = max(current, busy_end)
  if current < day_end:
    free.append((current, day_end))

  return free

async def day_has_bookings(db: AsyncSession, working_day: WorkingDay) -> bool:
  """
  Есть ли на дне любые брони (включая отменённые и проведённые).
  История броней привязана к дню — дни с записями не удаляются.
  """
  result = await db.scalar(
    select(exists().where(Booking.working_day_id == working_day.id))
  )
  return bool(result)

def day_is_future(working_day: WorkingDay) -> bool:
  """
  День строго в будущем относительно сейчас (сегодня и прошедшее — нет).
  """
  return working_day.date > datetime.now(TZ).date()

async def day_has_active_bookings(db: AsyncSession, working_day: WorkingDay) -> bool:
  """
  Есть ли на дне активные брони (ожидание и подтвержденные).
  Активные брони мешают деактивации дня — их нужно сначала отменить или перенести.
  """
  result = await db.scalar(
    select(exists().where(
      Booking.working_day_id == working_day.id,
      Booking.status.in_([BookingStatus.PENDING, BookingStatus.CONFIRMED]),
    ))
  )
  return bool(result)