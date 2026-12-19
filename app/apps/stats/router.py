# app/apps/stats/router.py
from fastapi import APIRouter
from sqlalchemy import func, select

from app.apps.booking.models import Booking, BookingStatus
from app.apps.services.models import BaseService, UserService
from app.apps.users.dependencies import CurrentAdminDep
from app.core.db.dependencies import AsyncSessionDep
from app.apps.working_days.utils import TZ

from .schemas import StatsResponse

router = APIRouter(prefix="/stats", tags=["stats"])

# локальное время проекта — считаем часы и месяцы по нему, а не по UTC
LOCAL_TZ = str(TZ)


@router.get("", response_model=StatsResponse)
async def get_stats(
  _: CurrentAdminDep,
  db: AsyncSessionDep,
) -> StatsResponse:
  """
  Статистика кабинета для администратора:
  популярность услуг, почасовая нагрузка и доход по месяцам.
  """
  # 1. Популярность услуг: все активные услуги, даже без проведённых занятий
  services = (
    await db.scalars(select(BaseService).where(BaseService.is_active))
  ).all()

  counts_stmt = (
    select(UserService.service_id, func.count().label("cnt"))
    .select_from(Booking)
    .join(UserService, Booking.user_service_id == UserService.id)
    .where(Booking.status == BookingStatus.COMPLETED)
    .group_by(UserService.service_id)
  )
  counts = dict((await db.execute(counts_stmt)).all())

  service_ratings = sorted(
    [
      {"service_name": svc.name, "bookings_count": counts.get(svc.id, 0)}
      for svc in services
    ],
    key=lambda item: item["bookings_count"],
    reverse=True,
  )

  # 2. Часы посещений: подтверждённые и состоявшиеся брони,
  #    час берём в локальной зоне проекта
  hour_expr = func.extract("hour", func.timezone(LOCAL_TZ, Booking.scheduled_at))
  hour_stmt = (
    select(hour_expr, func.count().label("cnt"))
    .where(Booking.status.in_([BookingStatus.CONFIRMED, BookingStatus.COMPLETED]))
    .group_by(hour_expr)
    .order_by(hour_expr)
  )
  hour_stats = [
    {"hour": row[0], "bookings_count": row[1]}
    for row in (await db.execute(hour_stmt)).all()
  ]

  # 3. Доход по месяцам: только проведённые занятия, по зафиксированной цене
  month_expr = func.to_char(func.timezone(LOCAL_TZ, Booking.scheduled_at), "YYYY-MM")
  income_stmt = (
    select(month_expr, func.sum(UserService.fixed_price).label("total"))
    .select_from(Booking)
    .join(UserService, Booking.user_service_id == UserService.id)
    .where(Booking.status == BookingStatus.COMPLETED)
    .group_by(month_expr)
    .order_by(month_expr)
  )
  monthly_income = [
    {"month": row[0], "total": row[1]}
    for row in (await db.execute(income_stmt)).all()
  ]

  return StatsResponse(
    service_ratings=service_ratings,
    hour_stats=hour_stats,
    monthly_income=monthly_income,
  )
