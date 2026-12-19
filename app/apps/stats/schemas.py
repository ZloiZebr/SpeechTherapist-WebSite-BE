# app/apps/stats/schemas.py
from decimal import Decimal

from pydantic import BaseModel, Field


class ServiceRatingItem(BaseModel):
    """Популярность одной услуги по состоявшимся занятиям."""
    service_name: str = Field(description="Название базовой услуги")
    bookings_count: int = Field(description="Количество состоявшихся занятий")


class HourStatItem(BaseModel):
    """Количество бронирований в конкретный час."""
    hour: int = Field(description="Час начала занятия (0-23, локальное время)")
    bookings_count: int = Field(description="Количество бронирований")


class MonthlyIncomeItem(BaseModel):
    """Доход за месяц по проведённым занятиям."""
    month: str = Field(description="Месяц в формате YYYY-MM")
    total: Decimal = Field(description="Суммарный доход за месяц")


class StatsResponse(BaseModel):
    """Агрегированная статистика для админ-панели."""
    service_ratings: list[ServiceRatingItem]
    hour_stats: list[HourStatItem]
    monthly_income: list[MonthlyIncomeItem]
