from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from app.apps.users.models import User

from fastapi import HTTPException, status

from app.apps.comments.models import Comment, CommentVote
from app.apps.users.models import User


async def get_comment_or_404(comment_id: int, db: AsyncSession) -> Comment:
  """Возвращает комментарий по id или бросает 404."""
  comment = await db.get(Comment, comment_id)
  if comment is None:
    raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Комментарий не найден")
  return comment


def votes_count_subqueries():
  """Счётчики лайков и дизлайков двумя подзапросами — без N+1."""
  likes_sq = (
    select(CommentVote.comment_id, func.count().label("n"))
    .where(CommentVote.value.is_(True))
    .group_by(CommentVote.comment_id)
    .subquery()
  )
  dislikes_sq = (
    select(CommentVote.comment_id, func.count().label("n"))
    .where(CommentVote.value.is_(False))
    .group_by(CommentVote.comment_id)
    .subquery()
  )
  return likes_sq, dislikes_sq


async def get_votes_count(comment_id: int, db: AsyncSession) -> tuple[int, int]:
  """(лайки, дизлайки) конкретного комментария."""
  likes = await db.scalar(
    select(func.count()).select_from(CommentVote).where(
      CommentVote.comment_id == comment_id,
      CommentVote.value.is_(True),
    )
  )
  dislikes = await db.scalar(
    select(func.count()).select_from(CommentVote).where(
      CommentVote.comment_id == comment_id,
      CommentVote.value.is_(False),
    )
  )
  return likes or 0, dislikes or 0


async def get_user_vote(comment_id: int, user_id: int, db: AsyncSession) -> bool | None:
  """Голос пользователя: True (лайк), False (дизлайк) или None (не голосовал)."""
  value = await db.scalar(
    select(CommentVote.value).where(
      CommentVote.comment_id == comment_id,
      CommentVote.user_id == user_id,
    )
  )
  return value


def ensure_can_edit(comment: Comment, user) -> None:
  """Редактировать/удалять комментарий может только его автор или админ."""
  if user is None or (comment.user_id != user.id and user.role != "admin"):
    raise HTTPException(
      status.HTTP_403_FORBIDDEN,
      detail="Можно изменять только свои комментарии",
    )

def build_author_name(user: User) -> str:
  """Имя автора из Python-объекта: «Фамилия Имя»."""
  return f"{user.surname} {user.name}"


def author_name_expr():
  """То же самое, но выражением для SQL-запросов (SELECT/JOIN)."""
  return User.surname + " " + User.name