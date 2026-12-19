from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, HTTPException, Query, status
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.apps.comments.utils import author_name_expr, build_author_name
from app.apps.reviews.utils import has_review
from app.apps.reviews.models import Review, ReviewVote
from app.apps.reviews.schemas import (
  RatingSummaryResponse,
  ReviewCreate,
  ReviewRejectRequest,
  ReviewResponse,
  ReviewUpdate,
  ReviewsFilterParams,
)
from app.apps.reviews.utils import (
  build_review_response,
  ensure_can_edit_review,
  get_rating_summary,
  get_review_or_404,
  get_user_vote,
  get_votes_count,
  has_attended_lesson,
  votes_count_subqueries,
)
from app.apps.users.dependencies import CurrentAdminDep, CurrentUserDep, CurrentUserOptionalDep
from app.apps.users.models import User
from app.core.db.dependencies import AsyncSessionDep

router = APIRouter(tags=["reviews"])


async def fetch_reviews_with_counts(
  db: AsyncSession,
  condition,
  order: str = "rating_desc",
) -> list[dict]:
  """Общий запрос списка отзывов с именем автора и счётчиками голосов."""
  likes_sq, dislikes_sq = votes_count_subqueries()
  stmt = (
    select(
      Review,
      author_name_expr(),
      func.coalesce(likes_sq.c.n, 0),
      func.coalesce(dislikes_sq.c.n, 0),
    )
    .join(User, Review.user_id == User.id)
    .outerjoin(likes_sq, likes_sq.c.review_id == Review.id)
    .outerjoin(dislikes_sq, dislikes_sq.c.review_id == Review.id)
    .where(condition)
  )
  if order == "newest":
    stmt = stmt.order_by(Review.created_at.desc())
  elif order == "rating_asc":
    stmt = stmt.order_by(Review.rating.asc(), Review.created_at.desc())
  else:  # rating_desc — по умолчанию: сначала лучшие, внутри группы — свежие
    stmt = stmt.order_by(Review.rating.desc(), Review.created_at.desc())

  rows = await db.execute(stmt)
  return [
    {"review": review, "author_name": author_name, "likes": likes, "dislikes": dislikes}
    for review, author_name, likes, dislikes in rows
  ]

@router.get("/reviews/pending")
async def get_pending_reviews(
  db: AsyncSessionDep,
  _: CurrentAdminDep,
) -> list[ReviewResponse]:
  raw = await fetch_reviews_with_counts(
    db,
    Review.is_approved.is_(False) & Review.rejection_reason.is_(None),
  )
  return [
    build_review_response(item["review"], item["author_name"], item["likes"], item["dislikes"], None)
    for item in raw
  ] 

# Средний рейтинг логопеда (публичный) — объявлено РАНЬШЕ /reviews/{review_id}!
@router.get("/reviews/rating")
async def get_rating(
  db: AsyncSessionDep,
) -> RatingSummaryResponse:
  return await get_rating_summary(db)


# Очередь на модерацию (только админ) — объявлено РАНЬШЕ /reviews/{review_id}!
@router.get("/reviews/pending")
async def get_pending_reviews(
  db: AsyncSessionDep,
  _: CurrentAdminDep,
) -> list[ReviewResponse]:
  raw = await fetch_reviews_with_counts(
    db,
    Review.is_approved.is_(False) & Review.rejection_reason.is_(None),
  )
  return [
    build_review_response(item["review"], item["author_name"], item["likes"], item["dislikes"], None)
    for item in raw
  ]


# Список отзывов (публичный; скрытые видят только их автор и админ)
@router.get("/reviews")
async def get_reviews(
  db: AsyncSessionDep,
  current_user: CurrentUserOptionalDep,
  filters: Annotated[ReviewsFilterParams, Query()],
) -> list[ReviewResponse]:
  # одобренные видят все; свои скрытые — автор; все скрытые — админ
  visible_condition = Review.is_approved.is_(True)
  if current_user is not None:
    visible_condition = visible_condition | (
      (Review.user_id == current_user.id) | (current_user.role == "admin")
    )

  raw = await fetch_reviews_with_counts(db, visible_condition, filters.order)

  result = []
  for item in raw:
    user_vote = (
      await get_user_vote(item["review"].id, current_user.id, db)
      if current_user is not None
      else None
    )
    result.append(
      build_review_response(
        item["review"],
        item["author_name"],
        item["likes"],
        item["dislikes"],
        user_vote,
      )
    )
  return result

@router.get("/reviews/can-create")
async def can_create_review(
  db: AsyncSessionDep,
  current_user: CurrentUserDep,
) -> dict:
  can = await has_attended_lesson(current_user.id, db) and not await has_review(current_user.id, db)
  return {"can_create": can}

# Создать отзыв (только посетивший занятие) — сразу уходит на модерацию
@router.post("/reviews", status_code=status.HTTP_201_CREATED)
async def create_review(
  review_create: ReviewCreate,
  db: AsyncSessionDep,
  current_user: CurrentUserDep,
) -> ReviewResponse:
  if not await has_attended_lesson(current_user.id, db):
    raise HTTPException(
      status.HTTP_403_FORBIDDEN,
      detail="Отзыв можно оставить только после посещённого занятия",
    )

  db_new_review = Review(
    user_id=current_user.id,
    rating=review_create.rating,
    content=review_create.content,
    is_approved=False,
  )
  db.add(db_new_review)
  try:
    await db.commit()
  except IntegrityError:
    await db.rollback()
    raise HTTPException(status.HTTP_409_CONFLICT, detail="Вы уже оставили отзыв")

  await db.refresh(db_new_review)
  return build_review_response(db_new_review, build_author_name(current_user), 0, 0, None)


# Редактировать свой отзыв (только автор) — правка возвращает на модерацию
@router.patch("/reviews/{review_id}")
async def update_review(
  review_id: int,
  review_update: ReviewUpdate,
  db: AsyncSessionDep,
  current_user: CurrentUserDep,
) -> ReviewResponse:
  review = await get_review_or_404(review_id, db)
  if review.user_id != current_user.id:
    raise HTTPException(status.HTTP_403_FORBIDDEN, detail="Можно изменять только свой отзыв")

  review.rating = review_update.rating
  review.content = review_update.content
  # правка возвращает отзыв на модерацию
  review.is_approved = False
  review.rejection_reason = None
  review.approved_at = None
  await db.commit()
  await db.refresh(review)

  author_name = await db.scalar(
    select(author_name_expr()).where(User.id == review.user_id)
  )
  likes, dislikes = await get_votes_count(review.id, db)
  user_vote = await get_user_vote(review.id, current_user.id, db)
  return build_review_response(review, author_name, likes, dislikes, user_vote)


# Удалить отзыв (автор или админ) — это же «отклонение» у модерации
@router.delete("/reviews/{review_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_review(
  review_id: int,
  db: AsyncSessionDep,
  current_user: CurrentUserDep,
) -> None:
  review = await get_review_or_404(review_id, db)
  ensure_can_edit_review(review, current_user)

  await db.delete(review)
  await db.commit()


# Одобрить отзыв (только админ)
@router.patch("/reviews/{review_id}/approve")
async def approve_review(
  review_id: int,
  db: AsyncSessionDep,
  _: CurrentAdminDep,
) -> ReviewResponse:
  review = await get_review_or_404(review_id, db)
  if review.is_approved:
    raise HTTPException(status.HTTP_409_CONFLICT, detail="Отзыв уже одобрен")

  review.is_approved = True
  review.approved_at = datetime.now(UTC)
  await db.commit()
  await db.refresh(review)

  author_name = await db.scalar(
    select(author_name_expr()).where(User.id == review.user_id)
  )
  likes, dislikes = await get_votes_count(review.id, db)
  return build_review_response(review, author_name, likes, dislikes, None)

# Отклонить отзыв (только админ) — с обязательной причиной
@router.patch("/reviews/{review_id}/reject")
async def reject_review(
  review_id: int,
  payload: ReviewRejectRequest,
  db: AsyncSessionDep,
  _: CurrentAdminDep,
) -> ReviewResponse:
  review = await get_review_or_404(review_id, db)
  if review.is_approved:
    raise HTTPException(status.HTTP_409_CONFLICT, detail="Отзыв уже одобрен")

  review.is_approved = False
  review.rejection_reason = payload.reason
  await db.commit()
  await db.refresh(review)

  author_name = await db.scalar(
    select(author_name_expr()).where(User.id == review.user_id)
  )
  likes, dislikes = await get_votes_count(review.id, db)
  return build_review_response(review, author_name, likes, dislikes, None)

# Поставить лайк (только одобренные отзывы)
@router.post("/reviews/{review_id}/like", status_code=status.HTTP_201_CREATED)
async def like_review(
  review_id: int,
  db: AsyncSessionDep,
  current_user: CurrentUserDep,
) -> dict:
  review = await get_review_or_404(review_id, db)
  if not review.is_approved:
    raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Отзыв не найден")
  return await set_vote(review, current_user.id, True, db)


# Снять лайк
@router.delete("/reviews/{review_id}/like")
async def unlike_review(
  review_id: int,
  db: AsyncSessionDep,
  current_user: CurrentUserDep,
) -> dict:
  await get_review_or_404(review_id, db)
  return await remove_vote(review_id, current_user.id, True, db)


# Поставить дизлайк (только одобренные отзывы)
@router.post("/reviews/{review_id}/dislike", status_code=status.HTTP_201_CREATED)
async def dislike_review(
  review_id: int,
  db: AsyncSessionDep,
  current_user: CurrentUserDep,
) -> dict:
  review = await get_review_or_404(review_id, db)
  if not review.is_approved:
    raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Отзыв не найден")
  return await set_vote(review, current_user.id, False, db)


# Снять дизлайк
@router.delete("/reviews/{review_id}/dislike")
async def undo_dislike_review(
  review_id: int,
  db: AsyncSessionDep,
  current_user: CurrentUserDep,
) -> dict:
  await get_review_or_404(review_id, db)
  return await remove_vote(review_id, current_user.id, False, db)


async def set_vote(
  review: Review,
  user_id: int,
  value: bool,
  db: AsyncSession,
) -> dict:
  """Ставит или переворачивает голос. Дубликат того же голоса — 409."""
  review_id = review.id  # захватываем до commit

  existing = await db.scalar(
    select(ReviewVote).where(
      ReviewVote.review_id == review_id,
      ReviewVote.user_id == user_id,
    )
  )
  if existing is not None:
    if existing.value == value:
      raise HTTPException(status.HTTP_409_CONFLICT, detail="Вы уже проголосовали так")
    existing.value = value  # смена мнения: дизлайк → лайк или обратно
  else:
    db.add(ReviewVote(review_id=review_id, user_id=user_id, value=value))

  try:
    await db.commit()
  except IntegrityError:
    await db.rollback()
    raise HTTPException(status.HTTP_409_CONFLICT, detail="Вы уже проголосовали так")

  likes, dislikes = await get_votes_count(review_id, db)
  return {
    "likes_count": likes,
    "dislikes_count": dislikes,
    "is_liked_by_me": value is True,
    "is_disliked_by_me": value is False,
  }


async def remove_vote(
  review_id: int,
  user_id: int,
  value: bool,
  db: AsyncSession,
) -> dict:
  """Снимает только свой голос нужного типа; другого типа — 404."""
  existing = await db.scalar(
    select(ReviewVote).where(
      ReviewVote.review_id == review_id,
      ReviewVote.user_id == user_id,
    )
  )
  if existing is None or existing.value != value:
    detail = "Лайк не найден" if value else "Дизлайк не найден"
    raise HTTPException(status.HTTP_404_NOT_FOUND, detail=detail)

  await db.delete(existing)
  await db.commit()
  likes, dislikes = await get_votes_count(review_id, db)
  return {
    "likes_count": likes,
    "dislikes_count": dislikes,
    "is_liked_by_me": False,
    "is_disliked_by_me": False,
  }
