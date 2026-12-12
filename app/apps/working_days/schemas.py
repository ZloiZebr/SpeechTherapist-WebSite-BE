from datetime import date, time
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, model_validator


class WorkingDaysBatchCreate(BaseModel):
  dates: Annotated[list[date], Field(min_length=1, description="Даты рабочих дней")]
  start_time: Annotated[time, Field(description="Начало рабочего дня")]
  end_time: Annotated[time, Field(description="Конец рабочего дня")]
  break_minutes: Annotated[int, Field(default=15, ge=0, le=120, description="Перерыв после занятия в минутах")]

  @model_validator(mode="after")
  def validate_interval(self) -> "WorkingDaysBatchCreate":
    if self.end_time <= self.start_time:
      raise ValueError("end_time должен быть позже start_time")
    if len(set(self.dates)) != len(self.dates):
      raise ValueError("Даты не должны повторяться")
    if any(d < date.today() for d in self.dates):
      raise ValueError("Нельзя назначать рабочие дни в прошлом")
    return self


class WorkingDayResponse(BaseModel):
  id: int
  date: date
  start_time: time
  end_time: time
  break_minutes: int
  is_active: bool

  model_config = ConfigDict(from_attributes=True)


class AvailabilityResponse(BaseModel):
  working_day_id: int
  date: date
  service_id: int
  available_starts: list[time]

class WorkingDayUpdate(BaseModel):
  start_time: time | None = None
  end_time: time | None = None
  break_minutes: Annotated[int | None, Field(ge=0, le=120)] = None

class AvailableDayResponse(BaseModel):
  id: int
  date: date