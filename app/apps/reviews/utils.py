from fastapi import HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.apps.booking.models import Booking, BookingStatus
from app.apps.reviews.models import Review, ReviewVote
from app.apps.services.models import UserService


async def has_attended_lesson(user_id: int, db: AsyncSession) -> bool:
  """Пользовался ли пользователь услугами: есть ли хоть одна проведённая бронь."""
  booking_id = await db.scalar(
    select(Booking.id)
    .join(UserService, Booking.user_service_id == UserService.id)
    .where(
      UserService.user_id == user_id,
      Booking.status == BookingStatus.COMPLETED,
    )
    .limit(1)
  )
  return booking_id is not None

async def has_review(user_id: int, db: AsyncSession) -> bool:
  """Оставлял ли пользователь отзыв (один на пользователя по констрейнту)."""
  review_id = await db.scalar(select(Review.id).where(Review.user_id == user_id))
  return review_id is not None

async def get_review_or_404(review_id: int, db: AsyncSession) -> Review:
  """Возвращает отзыв по id или бросает 404."""
  review = await db.get(Review, review_id)
  if review is None:
    raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Отзыв не найден")
  return review


def votes_count_subqueries():
  """Счётчики лайков и дизлайков двумя подзапросами — без N+1."""
  likes_sq = (
    select(ReviewVote.review_id, func.count().label("n"))
    .where(ReviewVote.value.is_(True))
    .group_by(ReviewVote.review_id)
    .subquery()
  )
  dislikes_sq = (
    select(ReviewVote.review_id, func.count().label("n"))
    .where(ReviewVote.value.is_(False))
    .group_by(ReviewVote.review_id)
    .subquery()
  )
  return likes_sq, dislikes_sq


async def get_votes_count(review_id: int, db: AsyncSession) -> tuple[int, int]:
  """(лайки, дизлайки) конкретного отзыва."""
  likes = await db.scalar(
    select(func.count()).select_from(ReviewVote).where(
      ReviewVote.review_id == review_id,
      ReviewVote.value.is_(True),
    )
  )
  dislikes = await db.scalar(
    select(func.count()).select_from(ReviewVote).where(
      ReviewVote.review_id == review_id,
      ReviewVote.value.is_(False),
    )
  )
  return likes or 0, dislikes or 0


async def get_user_vote(review_id: int, user_id: int, db: AsyncSession) -> bool | None:
  """Голос пользователя: True (лайк), False (дизлайк) или None (не голосовал)."""
  return await db.scalar(
    select(ReviewVote.value).where(
      ReviewVote.review_id == review_id,
      ReviewVote.user_id == user_id,
    )
  )


def ensure_can_edit_review(review: Review, user) -> None:
  """Удалять отзыв может автор или админ (редактировать — только автор, проверяется в роутере)."""
  if user is None or (review.user_id != user.id and user.role != "admin"):
    raise HTTPException(
      status.HTTP_403_FORBIDDEN,
      detail="Можно изменять только свой отзыв",
    )


def build_review_response(
  review: Review,
  author_name: str,
  likes: int,
  dislikes: int,
  user_vote: bool | None,
) -> dict:
  """Собирает payload ответа — и для ORM-объекта, и для строки из select."""
  return {
    "id": review.id,
    "user_id": review.user_id,
    "author_name": author_name,
    "rating": review.rating,
    "content": review.content,
    "created_at": review.created_at,
    "updated_at": review.updated_at,
    "is_approved": review.is_approved,
    "likes_count": likes,
    "dislikes_count": dislikes,
    "is_liked_by_me": user_vote is True,
    "is_disliked_by_me": user_vote is False,
    "rejection_reason": review.rejection_reason,
  }

async def get_rating_summary(db: AsyncSession) -> dict:
  """Средний рейтинг по одобренным отзывам и их количество."""
  avg_rating, reviews_count = (await db.execute(
    select(func.avg(Review.rating), func.count())
    .where(Review.is_approved.is_(True))
  )).one()
  if reviews_count == 0:
    return {"average_rating": None, "reviews_count": 0}
  return {
    "average_rating": round(float(avg_rating), 1),
    "reviews_count": reviews_count,
  }
