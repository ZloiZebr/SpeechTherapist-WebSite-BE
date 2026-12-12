from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from fastapi import HTTPException, status

from app.apps.articles.models import Article, ArticleLike


async def get_article_or_404(slug: str, db: AsyncSession) -> Article:
  """Возвращает статью по slug или бросает 404."""
  article = await db.scalar(select(Article).where(Article.slug == slug))
  if article is None:
    raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Статья не найдена")
  return article


def likes_count_subquery():
  """Счётчик лайков одним подзапросом — без N+1 в списках."""
  return (
    select(ArticleLike.article_id, func.count().label("likes_count"))
    .group_by(ArticleLike.article_id)
    .subquery()
  )


async def get_likes_count(article_id: int, db: AsyncSession) -> int:
  """Количество лайков конкретной статьи."""
  return await db.scalar(
    select(func.count()).select_from(ArticleLike).where(ArticleLike.article_id == article_id)
  ) or 0


async def is_liked_by_user(article_id: int, user_id: int, db: AsyncSession) -> bool:
  """Лайкнул ли пользователь статью."""
  like_id = await db.scalar(
    select(ArticleLike.id).where(
      ArticleLike.article_id == article_id,
      ArticleLike.user_id == user_id,
    )
  )
  return like_id is not None
