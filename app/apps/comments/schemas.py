from datetime import datetime
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field


class CommentCreate(BaseModel):
  content: str = Field(..., min_length=1, max_length=2000)


class CommentUpdate(BaseModel):
  content: str = Field(..., min_length=1, max_length=2000)


class CommentResponse(BaseModel):
  model_config = ConfigDict(from_attributes=True)

  id: int
  article_id: int
  user_id: int
  author_name: str
  content: str
  created_at: datetime
  updated_at: datetime | None = None
  likes_count: int
  dislikes_count: int
  is_liked_by_me: bool = False
  is_disliked_by_me: bool = False
  is_approved: bool = False
  is_deleted: bool = False
  deletion_reason: str | None = None

class CommentModerationResponse(CommentResponse):
  article_title: str
  article_slug: str

class CommentDelete(BaseModel):
  reason: Annotated[str | None, Field(max_length=500)] = None