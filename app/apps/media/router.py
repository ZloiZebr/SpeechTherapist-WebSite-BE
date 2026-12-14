import uuid
from pathlib import Path
from typing import Annotated

from fastapi import APIRouter, File, Form, HTTPException, UploadFile, status
from sqlalchemy import select

from app.apps.media.models import MediaItem
from app.apps.media.schemas import MediaResponse, MediaUpdate, Section
from app.apps.users.dependencies import CurrentAdminDep
from app.core.db.dependencies import AsyncSessionDep

router = APIRouter(prefix="/media", tags=["media"])

UPLOAD_DIR = Path("uploads")
MAX_SIZE = 100 * 1024 * 1024  # 100 МБ

ALLOWED_PHOTO = {".jpg", ".jpeg", ".png", ".webp"}
ALLOWED_VIDEO = {".mp4", ".webm"}

# какой раздел принимает какие типы файлов
SECTION_RULES: dict[Section, set[str]] = {
    "carousel": ALLOWED_PHOTO | ALLOWED_VIDEO,   # и фото, и видео
    "article": ALLOWED_PHOTO,                    # только фото
    "gallery_photo": ALLOWED_PHOTO,
    "gallery_video": ALLOWED_VIDEO,
}


@router.get("", response_model=list[MediaResponse])
async def get_media(
    section: Section,
    db: AsyncSessionDep,
    article_id: int | None = None,
) -> list[MediaItem]:
    """Публичный список медиа раздела (карусель, галерея, фото статьи)."""
    query = select(MediaItem).where(MediaItem.section == section)
    if article_id is not None:
        query = query.where(MediaItem.article_id == article_id)
    items = (await db.scalars(query.order_by(MediaItem.created_at))).all()
    return list(items)


@router.post("", response_model=MediaResponse, status_code=status.HTTP_201_CREATED)
async def upload_media(
    section: Annotated[Section, Form()],
    file: Annotated[UploadFile, File()],
    db: AsyncSessionDep,
    admin: CurrentAdminDep,
    title: Annotated[str | None, Form()] = None,
    article_id: Annotated[int | None, Form()] = None,
) -> MediaItem:
    """Загрузка файла администратором в выбранный раздел."""
    ext = Path(file.filename or "").suffix.lower()
    if ext not in SECTION_RULES[section]:
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            detail=f"Раздел '{section}' не принимает файлы типа {ext}",
        )

    media_type = "video" if ext in ALLOWED_VIDEO else "photo"

    if section == "article":
        if article_id is None:
            raise HTTPException(
                status.HTTP_400_BAD_REQUEST,
                detail="Для раздела 'article' обязателен article_id",
            )
        from app.apps.articles.models import Article
        article = await db.get(Article, article_id)
        if article is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Статья не найдена")
    else:
        article_id = None  # игнорируем, если передали лишнее

    # имя генерируем сами — filename от пользователя не используем
    (UPLOAD_DIR / section).mkdir(parents=True, exist_ok=True)
    name = f"{uuid.uuid4().hex}{ext}"

    size = 0
    with open(UPLOAD_DIR / section / name, "wb") as out:
        while chunk := await file.read(1024 * 1024):
            size += len(chunk)
            if size > MAX_SIZE:
                out.close()
                (UPLOAD_DIR / section / name).unlink()
                raise HTTPException(
                    status.HTTP_400_BAD_REQUEST,
                    detail="Файл слишком большой (лимит 100 МБ)",
                )
            out.write(chunk)

    item = MediaItem(
        section=section,
        media_type=media_type,
        url=f"/uploads/{section}/{name}",
        title=title,
        article_id=article_id,
        uploaded_by_id=admin.id,
    )
    db.add(item)
    await db.commit()
    await db.refresh(item)
    return item

@router.patch("/{item_id}", response_model=MediaResponse)
async def update_media(
    item_id: int,
    media_update: MediaUpdate,
    db: AsyncSessionDep,
    _: CurrentAdminDep,
) -> MediaItem:
    """Меняет название или привязку к статье. Только админ."""
    item = await db.get(MediaItem, item_id)
    if item is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Файл не найден")

    data = media_update.model_dump(exclude_unset=True)

    # если меняем привязку к статье — проверяем, что статья существует
    if "article_id" in data and data["article_id"] is not None:
        from app.apps.articles.models import Article
        if await db.get(Article, data["article_id"]) is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Статья не найдена")

    for field, value in data.items():
        setattr(item, field, value)
    await db.commit()
    await db.refresh(item)
    return item


@router.delete("/{item_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_media(
    item_id: int,
    db: AsyncSessionDep,
    _: CurrentAdminDep,
) -> None:
    """Удаляет запись и файл с диска."""
    item = await db.get(MediaItem, item_id)
    if item is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Файл не найден")

    # удаляем физический файл
    (UPLOAD_DIR / item.section / Path(item.url).name).unlink(missing_ok=True)
    await db.delete(item)
    await db.commit()
