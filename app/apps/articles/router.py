from datetime import UTC, datetime

from fastapi import APIRouter, HTTPException, status
from sqlalchemy import func, select, update
from sqlalchemy.exc import IntegrityError

from app.apps.articles.models import Article, ArticleLike
from app.apps.articles.schemas import (
  ArticleCreate,
  ArticleResponse,
  ArticleShortResponse,
  ArticleUpdate,
)
from app.apps.articles.utils import (
  get_article_or_404,
  get_likes_count,
  is_liked_by_user,
  likes_count_subquery,
)
from app.apps.users.dependencies import CurrentAdminDep, CurrentUserDep, CurrentUserOptionalDep
from app.core.db.dependencies import AsyncSessionDep

router = APIRouter(prefix="/articles", tags=["articles"])


# Список опубликованных статей (публичный)
@router.get("")
async def get_articles(db: AsyncSessionDep) -> list[ArticleShortResponse]:
  likes_sq = likes_count_subquery()
  rows = await db.execute(
    select(Article, func.coalesce(likes_sq.c.likes_count, 0).label("likes_count"))
    .outerjoin(likes_sq, likes_sq.c.article_id == Article.id)
    .where(Article.is_published.is_(True))
    .order_by(Article.published_at.desc().nullslast(), Article.created_at.desc())
  )
  result = []
  for article, likes_count in rows:
    article.likes_count = likes_count  # вычисляемое поле — дописываем объекту
    result.append(article)
  return result


# Детальная статья (публичная, черновик видит только админ)
@router.get("/{slug}")
async def get_article(
  slug: str,
  db: AsyncSessionDep,
  current_user: CurrentUserOptionalDep,
) -> ArticleResponse:
  article = await get_article_or_404(slug, db)
  if not article.is_published and (current_user is None or current_user.role != "admin"):
    raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Статья не найдена")

  if article.is_published:
    # атомарный инкремент просмотров прямо в БД
    await db.execute(
      update(Article)
      .where(Article.id == article.id)
      .values(views_count=Article.views_count + 1)
    )
    await db.commit()
    await db.refresh(article)

  article.likes_count = await get_likes_count(article.id, db)
  article.is_liked_by_me = (
    await is_liked_by_user(article.id, current_user.id, db)
    if current_user is not None
    else False
  )
  return article


# Создание статьи (только админ)
@router.post("", status_code=status.HTTP_201_CREATED)
async def create_article(
  article_create: ArticleCreate,
  db: AsyncSessionDep,
  admin: CurrentAdminDep,
) -> ArticleResponse:
  db_new_article = Article(
    **article_create.model_dump(),
    author_id=admin.id,
  )
  if article_create.is_published:
    db_new_article.published_at = datetime.now(UTC)
  db.add(db_new_article)
  try:
    await db.commit()
  except IntegrityError:
    await db.rollback()
    raise HTTPException(status.HTTP_409_CONFLICT, detail="Статья с таким slug уже существует")
  await db.refresh(db_new_article)
  db_new_article.likes_count = 0
  db_new_article.is_liked_by_me = False
  return db_new_article


# Редактирование статьи (только админ)
@router.patch("/{slug}")
async def update_article(
  slug: str,
  article_update: ArticleUpdate,
  db: AsyncSessionDep,
  admin: CurrentAdminDep,
) -> ArticleResponse:
  article = await get_article_or_404(slug, db)
  data = article_update.model_dump(exclude_unset=True)

  # публикация впервые — фиксируем момент
  if data.get("is_published") and article.published_at is None:
    article.published_at = datetime.now(UTC)

  for field, value in data.items():
    setattr(article, field, value)
  await db.commit()
  await db.refresh(article)
  article.likes_count = await get_likes_count(article.id, db)
  article.is_liked_by_me = await is_liked_by_user(article.id, admin.id, db)
  return article


# Удаление статьи (только админ) — лайки уйдут каскадом
@router.delete("/{slug}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_article(
  slug: str,
  db: AsyncSessionDep,
  _: CurrentAdminDep,
) -> None:
  article = await get_article_or_404(slug, db)
  await db.delete(article)
  await db.commit()


# Поставить лайк (только авторизованные)
@router.post("/{slug}/like", status_code=status.HTTP_201_CREATED)
async def like_article(
  slug: str,
  db: AsyncSessionDep,
  current_user: CurrentUserDep,
) -> dict:
  article = await get_article_or_404(slug, db)
  if not article.is_published:
    raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Статья не найдена")

  article_id = article.id  # захватываем до commit
  db.add(ArticleLike(article_id=article_id, user_id=current_user.id))
  try:
    await db.commit()
  except IntegrityError:
    await db.rollback()
    raise HTTPException(status.HTTP_409_CONFLICT, detail="Вы уже лайкнули эту статью")

  return {"likes_count": await get_likes_count(article_id, db), "is_liked_by_me": True}


# Снять лайк (только авторизованные)
@router.delete("/{slug}/like")
async def unlike_article(
  slug: str,
  db: AsyncSessionDep,
  current_user: CurrentUserDep,
) -> dict:
  article = await get_article_or_404(slug, db)
  article_id = article.id  # захватываем до commit
  result = await db.execute(
    select(ArticleLike).where(
      ArticleLike.article_id == article_id,
      ArticleLike.user_id == current_user.id,
    )
  )
  like = result.scalar_one_or_none()
  if like is None:
    raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Лайк не найден")

  await db.delete(like)
  await db.commit()
  return {"likes_count": await get_likes_count(article_id, db), "is_liked_by_me": False}