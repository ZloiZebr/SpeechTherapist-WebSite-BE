from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field

Section = Literal["carousel", "article", "gallery_photo", "gallery_video"]


class MediaResponse(BaseModel):
    id: int
    section: Section
    media_type: Literal["photo", "video"]
    url: str
    title: str | None
    article_id: int | None
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)

class MediaUpdate(BaseModel):
    """Всё опционально — меняется только переданное."""
    title: Annotated[str | None, Field(min_length=1, max_length=255)] = None
    article_id: int | None = None