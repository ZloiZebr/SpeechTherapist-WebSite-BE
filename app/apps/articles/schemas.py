from datetime import datetime
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field


class ArticleCreate(BaseModel):
  slug: Annotated[
    str,
    Field(pattern=r"^[a-z0-9]+(?:-[a-z0-9]+)*$", max_length=255,
          description="URL-адрес статьи, только латиница, цифры и дефис"),
  ]
  title: Annotated[str, Field(min_length=1, max_length=255)]
  summary: Annotated[str | None, Field(max_length=500)] = None
  content: Annotated[str, Field(min_length=1)]
  cover_image_url: Annotated[str | None, Field(max_length=500)] = None
  is_published: Annotated[bool, Field(description="Опубликовать сразу")] = False


class ArticleUpdate(BaseModel):
  title: Annotated[str | None, Field(min_length=1, max_length=255)] = None
  summary: Annotated[str | None, Field(max_length=500)] = None
  content: Annotated[str | None, Field(min_length=1)] = None
  cover_image_url: Annotated[str | None, Field(max_length=500)] = None
  is_published: bool | None = None


class ArticleResponse(BaseModel):
  id: int
  slug: str
  title: str
  summary: str | None
  content: str
  cover_image_url: str | None
  is_published: bool
  published_at: datetime | None
  author_id: int
  created_at: datetime
  updated_at: datetime
  views_count: int
  likes_count: int
  is_liked_by_me: bool = False

  model_config = ConfigDict(from_attributes=True)


class ArticleShortResponse(BaseModel):
    """Краткий вариант для списков — без полного content."""
    id: int
    slug: str
    title: str
    summary: str | None
    cover_image_url: str | None
    is_published: bool
    published_at: datetime | None
    author_id: int
    likes_count: int
    views_count: int

    model_config = ConfigDict(from_attributes=True)

class PaginatedArticles(BaseModel):
    page: int
    size: int
    total: int
    articles: list[ArticleShortResponse]
    
class Config:
  orm_mode = True  # Добавляем эту строку