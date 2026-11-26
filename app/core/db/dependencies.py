from typing import Annotated
from fastapi import Depends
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
