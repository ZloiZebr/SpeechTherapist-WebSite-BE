from datetime import datetime
from typing import Annotated, Literal

from fastapi import Query
from pydantic import BaseModel, ConfigDict, Field


class ReviewCreate(BaseModel):
  rating: int = Field(..., ge=1, le=5, description="Оценка от 1 до 5")
  content: str = Field(..., min_length=1, max_length=3000, description="Текст отзыва")


class ReviewUpdate(BaseModel):
  rating: int = Field(..., ge=1, le=5, description="Оценка от 1 до 5")
  content: str = Field(..., min_length=1, max_length=3000, description="Текст отзыва")


class ReviewResponse(BaseModel):
  model_config = ConfigDict(from_attributes=True)

  id: int
  user_id: int
  author_name: str
  rating: int
  content: str
  created_at: datetime
  updated_at: datetime | None = None
  likes_count: int
  dislikes_count: int
  is_liked_by_me: bool = False
  is_disliked_by_me: bool = False
  is_approved: bool = False
  rejection_reason: str | None = None

class RatingSummaryResponse(BaseModel):
  average_rating: float | None = Field(description="Средний рейтинг по одобренным отзывам (None, если отзывов нет)")
  reviews_count: int = Field(description="Количество одобренных отзывов")

class ReviewsFilterParams(BaseModel):
  order: Annotated[
    Literal["newest", "rating_desc", "rating_asc"],
    Query(description="Порядок отзывов: rating_desc — сначала лучшие (по умолчанию), newest — сначала новые, rating_asc — сначала худшие"),
  ] = "rating_desc"

class ReviewRejectRequest(BaseModel):
  reason: str = Field(..., min_length=5, max_length=500, description="Причина отклонения отзыва")