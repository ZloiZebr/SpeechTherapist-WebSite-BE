from datetime import date, time

from sqlalchemy import Date, Time
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db.session import Base


class WorkingDay(Base):
  __tablename__ = "working_days"

  id: Mapped[int] = mapped_column(primary_key=True)
  date: Mapped[date] = mapped_column(Date)
  start_time: Mapped[time] = mapped_column(Time)
  end_time: Mapped[time] = mapped_column(Time)
  break_minutes: Mapped[int] = mapped_column(default=15)
  is_active: Mapped[bool] = mapped_column(default=True)

  