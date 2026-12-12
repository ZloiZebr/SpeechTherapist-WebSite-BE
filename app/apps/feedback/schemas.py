import re
from datetime import datetime
from typing import Annotated

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator


class FeedbackCreate(BaseModel):
  name: Annotated[str, Field(min_length=2, max_length=100)]
  email: EmailStr
  phone: Annotated[str | None, Field(max_length=20)] = None
  question: Annotated[str, Field(min_length=10, max_length=2000)]

  @field_validator("name")
  @classmethod
  def strip_name(cls, value: str) -> str:
    return value.strip()

  @field_validator("phone")
  @classmethod
  def normalize_phone(cls, value: str | None) -> str | None:
    if value is None:
      return None
    cleaned = value.strip()
    if not cleaned:
      return None
    if not re.fullmatch(r"^\+?[0-9\s\-()]{7,20}$", cleaned):
      raise ValueError("Некорректный номер телефона")
    return cleaned


class FeedbackAnswerUpdate(BaseModel):
  answer: Annotated[str, Field(min_length=5, max_length=4000)]
  resend: bool = False  # отправить письмо повторно с новым ответом


class FeedbackResponse(BaseModel):
  model_config = ConfigDict(from_attributes=True)

  id: int
  name: str
  email: EmailStr
  phone: str | None
  question: str
  answer: str | None
  is_answered: bool
  answered_at: datetime | None
  created_at: datetime
