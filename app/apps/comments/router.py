from datetime import UTC, datetime

from fastapi import APIRouter, HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from app.apps.articles.models import Article
from app.apps.articles.utils import get_article_or_404
from app.apps.comments.models import Comment, CommentVote
from app.apps.comments.schemas import CommentDelete, CommentModerationResponse, CommentCreate, CommentResponse, CommentUpdate
from app.apps.comments.utils import (
  author_name_expr,
  build_author_name,
  ensure_can_edit,
  get_comment_or_404,
  get_user_vote,
  get_votes_count,
  votes_count_subqueries,
)
from app.apps.users.dependencies import CurrentAdminDep, CurrentUserDep, CurrentUserOptionalDep
from app.apps.users.models import User
from app.core.db.dependencies import AsyncSessionDep

router = APIRouter(tags=["comments"])


def build_comment_response(
  comment: Comment,
  author_name: str,
  likes: int,
  dislikes: int,
  user_vote: bool | None,
) -> dict:
  """Собирает payload ответа — и для ORM-объекта, и для строки из select."""
  return {
    "id": comment.id,
    "article_id": comment.article_id,
    "user_id": comment.user_id,
    "author_name": author_name,
    "content": comment.content,
    "created_at": comment.created_at,
    "updated_at": comment.updated_at,
    "is_approved": comment.is_approved,
    "is_deleted": comment.is_deleted,
    "deletion_reason": comment.deletion_reason,
    "likes_count": likes,
    "dislikes_count": dislikes,
    "is_liked_by_me": user_vote is True,
    "is_disliked_by_me": user_vote is False,
  }

async def fetch_comments_with_counts(
  db: AsyncSessionDep,
  condition,
) -> list[dict]:
  """Общий запрос списка комментариев с именем автора и счётчиками голосов."""
  likes_sq, dislikes_sq = votes_count_subqueries()
  rows = await db.execute(
    select(
      Comment,
      author_name_expr(),
      func.coalesce(likes_sq.c.n, 0),
      func.coalesce(dislikes_sq.c.n, 0),
    )
    .join(User, Comment.user_id == User.id)
    .outerjoin(likes_sq, likes_sq.c.comment_id == Comment.id)
    .outerjoin(dislikes_sq, dislikes_sq.c.comment_id == Comment.id)
    .where(condition)
    .order_by(Comment.created_at.asc())
  )
  return [
    {"comment": comment, "author_name": author_name, "likes": likes, "dislikes": dislikes}
    for comment, author_name, likes, dislikes in rows
  ]


# Очередь на модерацию (только админ) — объявлено РАНЬШЕ /comments/{comment_id}!
@router.get("/comments/pending")
async def get_pending_comments(
  db: AsyncSessionDep,
  _: CurrentAdminDep,
) -> list[CommentModerationResponse]:
  raw = await fetch_comments_with_counts(
    db,
    Comment.is_approved.is_(False) & Comment.is_deleted.is_(False),
  )

  # названия и slug статей одним запросом по всем id из очереди
  article_ids = {item["comment"].article_id for item in raw}
  articles_by_id: dict[int, Article] = {}
  if article_ids:
    rows = await db.execute(select(Article).where(Article.id.in_(article_ids)))
    articles_by_id = {a.id: a for a in rows.scalars().all()}

  result = []
  for item in raw:
    comment = item["comment"]
    article = articles_by_id.get(comment.article_id)
    result.append({
      **build_comment_response(comment, item["author_name"], item["likes"], item["dislikes"], None),
      "article_title": article.title if article else "Статья удалена",
      "article_slug": article.slug if article else "",
    })
  return result


# Список комментариев к статье (публичный, черновик — только админ)
@router.get("/articles/{slug}/comments")
async def get_comments(
  slug: str,
  db: AsyncSessionDep,
  current_user: CurrentUserOptionalDep,
) -> list[CommentResponse]:
  article = await get_article_or_404(slug, db)
  if not article.is_published and (current_user is None or current_user.role != "admin"):
    raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Статья не найдена")

  # одобренные видят все; свои — автор (в том числе отклонённые, с причиной); всё — админ
  visible_condition = Comment.is_approved.is_(True) & Comment.is_deleted.is_(False)
  if current_user is not None:
    if current_user.role == "admin":
      # админ видит все комментарии статьи, включая удалённые
      visible_condition = Comment.article_id == article.id
    else:
      # обычный пользователь: одобренные + только свои (даже удалённые — с плашкой причины)
      visible_condition = visible_condition | (Comment.user_id == current_user.id)

  raw = await fetch_comments_with_counts(
    db,
    (Comment.article_id == article.id) & visible_condition,
  )

  result = []
  for item in raw:
    user_vote = (
      await get_user_vote(item["comment"].id, current_user.id, db)
      if current_user is not None
      else None
    )
    result.append(
      build_comment_response(
        item["comment"],
        item["author_name"],
        item["likes"],
        item["dislikes"],
        user_vote,
      )
    )
  return result


# Создать комментарий (только авторизованные) — сразу уходит на модерацию
@router.post("/articles/{slug}/comments", status_code=status.HTTP_201_CREATED)
async def create_comment(
  slug: str,
  comment_create: CommentCreate,
  db: AsyncSessionDep,
  current_user: CurrentUserDep,
) -> CommentResponse:
  article = await get_article_or_404(slug, db)
  if not article.is_published:
    raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Статья не найдена")

  db_new_comment = Comment(
    article_id=article.id,
    user_id=current_user.id,
    content=comment_create.content,
    is_approved=False,
  )
  db.add(db_new_comment)
  await db.commit()
  await db.refresh(db_new_comment)

  return build_comment_response(db_new_comment, build_author_name(current_user), 0, 0, None)


# Редактировать комментарий (автор или админ)
@router.patch("/comments/{comment_id}")
async def update_comment(
  comment_id: int,
  comment_update: CommentUpdate,
  db: AsyncSessionDep,
  current_user: CurrentUserDep,
) -> CommentResponse:
  comment = await get_comment_or_404(comment_id, db)
  ensure_can_edit(comment, current_user)

  comment.content = comment_update.content
  # правка возвращает комментарий на модерацию
  comment.is_approved = False
  comment.approved_at = None
  await db.commit()
  await db.refresh(comment)

  author_name = await db.scalar(
    select(author_name_expr()).where(User.id == comment.user_id)
  )
  likes, dislikes = await get_votes_count(comment.id, db)
  user_vote = await get_user_vote(comment.id, current_user.id, db)
  return build_comment_response(comment, author_name, likes, dislikes, user_vote)


# Удалить комментарий (автор или админ) — это же «отклонение» у модерации
@router.delete("/comments/{comment_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_comment(
  comment_id: int,
  db: AsyncSessionDep,
  admin: CurrentAdminDep,
  payload: CommentDelete | None = None,
) -> None:
  comment = await db.scalar(select(Comment).where(Comment.id == comment_id))
  if comment is None:
    raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Комментарий не найден")

  comment.is_deleted = True
  comment.deletion_reason = payload.reason if payload and payload.reason else None
  await db.commit()

# Одобрить комментарий (только админ)
@router.patch("/comments/{comment_id}/approve")
async def approve_comment(
  comment_id: int,
  db: AsyncSessionDep,
  _: CurrentAdminDep,
) -> CommentResponse:
  comment = await get_comment_or_404(comment_id, db)
  if comment.is_approved:
    raise HTTPException(status.HTTP_409_CONFLICT, detail="Комментарий уже одобрен")

  comment.is_approved = True
  comment.approved_at = datetime.now(UTC)
  await db.commit()
  await db.refresh(comment)

  author_name = await db.scalar(
    select(author_name_expr()).where(User.id == comment.user_id)
  )
  likes, dislikes = await get_votes_count(comment.id, db)
  return build_comment_response(comment, author_name, likes, dislikes, None)


# Поставить лайк (только авторизованные)
@router.post("/comments/{comment_id}/like", status_code=status.HTTP_201_CREATED)
async def like_comment(
  comment_id: int,
  db: AsyncSessionDep,
  current_user: CurrentUserDep,
) -> dict:
  comment = await get_comment_or_404(comment_id, db)
  if not comment.is_approved:
    raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Комментарий не найден")
  return await set_vote(comment, current_user.id, True, db)


# Снять лайк (только авторизованные)
@router.delete("/comments/{comment_id}/like")
async def unlike_comment(
  comment_id: int,
  db: AsyncSessionDep,
  current_user: CurrentUserDep,
) -> dict:
  await get_comment_or_404(comment_id, db)
  return await remove_vote(comment_id, current_user.id, True, db)


# Поставить дизлайк (только авторизованные)
@router.post("/comments/{comment_id}/dislike", status_code=status.HTTP_201_CREATED)
async def dislike_comment(
  comment_id: int,
  db: AsyncSessionDep,
  current_user: CurrentUserDep,
) -> dict:
  comment = await get_comment_or_404(comment_id, db)
  if not comment.is_approved:
    raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Комментарий не найден")
  return await set_vote(comment, current_user.id, False, db)


# Снять дизлайк (только авторизованные)
@router.delete("/comments/{comment_id}/dislike")
async def undo_dislike_comment(
  comment_id: int,
  db: AsyncSessionDep,
  current_user: CurrentUserDep,
) -> dict:
  await get_comment_or_404(comment_id, db)
  return await remove_vote(comment_id, current_user.id, False, db)


async def set_vote(
  comment: Comment,
  user_id: int,
  value: bool,
  db: AsyncSessionDep,
) -> dict:
  """Ставит или переворачивает голос. Дубликат того же голоса — 409."""
  comment_id = comment.id  # захватываем до commit

  existing = await db.scalar(
    select(CommentVote).where(
      CommentVote.comment_id == comment_id,
      CommentVote.user_id == user_id,
    )
  )
  if existing is not None:
    if existing.value == value:
      raise HTTPException(status.HTTP_409_CONFLICT, detail="Вы уже проголосовали так")
    existing.value = value  # смена мнения: дизлайк → лайк или обратно
  else:
    db.add(CommentVote(comment_id=comment_id, user_id=user_id, value=value))

  try:
    await db.commit()
  except IntegrityError:
    await db.rollback()
    raise HTTPException(status.HTTP_409_CONFLICT, detail="Вы уже проголосовали так")

  likes, dislikes = await get_votes_count(comment_id, db)
  return {
    "likes_count": likes,
    "dislikes_count": dislikes,
    "is_liked_by_me": value is True,
    "is_disliked_by_me": value is False,
  }


async def remove_vote(
  comment_id: int,
  user_id: int,
  value: bool,
  db: AsyncSessionDep,
) -> dict:
  """Снимает только свой голос нужного типа; другого типа — 404."""
  existing = await db.scalar(
    select(CommentVote).where(
      CommentVote.comment_id == comment_id,
      CommentVote.user_id == user_id,
    )
  )
  if existing is None or existing.value != value:
    detail = "Лайк не найден" if value else "Дизлайк не найден"
    raise HTTPException(status.HTTP_404_NOT_FOUND, detail=detail)

  await db.delete(existing)
  await db.commit()
  likes, dislikes = await get_votes_count(comment_id, db)
  return {
    "likes_count": likes,
    "dislikes_count": dislikes,
    "is_liked_by_me": False,
    "is_disliked_by_me": False,
  }
