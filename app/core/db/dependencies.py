from typing import Annotated

from sqlalchemy.orm import Session
from fastapi import Depends
from collections.abc import Generator

from app.core.db.session import SessionLocal


def get_db() -> Generator[Session, None, None]: # Возвращаемый тип Generator[Session, None, None] означает: генератор yield’ит Session, ничего внутрь не принимает (.send не используется), и ничего не возвращает (return без значения → None).
  """
  Зависимость для получения сессии базы данных.
  Создаёт новую сессию для каждого запроса и закрывает её после обработки.
  """
  db: Session = SessionLocal()
  try: # Гарантирует закрытие сессии (db.close()) после выполнения запроса, даже если произойдёт ошибка.
    yield db # Если написать return, до db.close() функция не доберётся, в итоге сессия останется открытой в памяти.
  finally:
    db.close()


SessionDep = Annotated[Session, Depends(get_db)]



# --------------- Асинхронная сессия -------------------------
from sqlalchemy.ext.asyncio import AsyncSession
from collections.abc import AsyncGenerator

from app.core.db.session import AsyncSessionLocal


async def get_async_db() -> AsyncGenerator[AsyncSession, None]: # Возвращаемый тип AsyncGenerator[AsyncSession, None] означает: асинхронный генератор yield’ит AsyncSession и ничего не принимает внутрь через .asend().
  """
  Предоставляет асинхронную сессию SQLAlchemy для работы с базой данных PostgreSQL.
  """
  async with AsyncSessionLocal() as db:
    yield db


AsyncSessionDep = Annotated[AsyncSession, Depends(get_async_db)]
