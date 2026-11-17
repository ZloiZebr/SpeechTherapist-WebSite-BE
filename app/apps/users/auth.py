import uuid

import jwt
from datetime import datetime, timedelta, UTC
from passlib.context import CryptContext
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.apps.users.models import User
from app.core.config import settings

# Создаём контекст для хеширования с использованием bcrypt
pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")


def hash_password(password: str) -> str:
  """
  Преобразует пароль в хеш с использованием bcrypt.
  """
  return pwd_context.hash(password)


def verify_password(plain_password: str, hashed_password: str) -> bool:
  """
  Проверяет, соответствует ли введённый пароль сохранённому хешу.
  """
  return pwd_context.verify(plain_password, hashed_password)


def create_access_token(data: dict) -> str:
  """
  Создаёт JWT (access) с коротким сроком действия и с payload (sub, role, exp, token_type).
  """
  to_encode = data.copy()
  expire = datetime.now(UTC) + timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES)
  to_encode.update({
    "exp": expire,
    "token_type": "access",
  })
  access_token = jwt.encode( # Можно назвать: encoded_jwt
    payload=to_encode,
    key=settings.SECRET_KEY,
    algorithm=settings.ALGORITHM
  )
  return access_token


def create_refresh_token(data: dict) -> str:
  """
  Создаёт JWT (refresh) с длительным сроком действия и с payload (sub, exp, token_type).
  """
  to_encode = data.copy()
  expire = datetime.now(UTC) + timedelta(days=settings.REFRESH_TOKEN_EXPIRE_DAYS)
  jti = str(uuid.uuid4()) # Генерируем уникальный ID для токена
  to_encode.update({
    "exp": expire,
    "jti": jti,
    "token_type": "refresh",
  })
  refresh_token = jwt.encode( # Можно назвать: encoded_jwt
    payload=to_encode,
    key=settings.SECRET_KEY,
    algorithm=settings.ALGORITHM
  )
  return refresh_token, jti # Дополнительно возвращаем jti, чтобы записать в базу


async def authenticate_user(email: str, password: str, db: AsyncSession) -> User | None:
  user = await db.scalar(
    select(User).where(User.email == email, User.is_active == True)
  )

  if user is None or not verify_password(password, user.hashed_password):
    return None
  return user


# CryptContext из passlib.context - управляет хешированием. Он поддерживает разные алгоритмы, но мы указываем schemes=["bcrypt"] для использования bcrypt. Параметр deprecated="auto" позволяет автоматически обрабатывать устаревшие схемы хеширования, если они встретятся.
# hash_password: Преобразует пароль в хеш, например, "$2b$12$...", где:
# $2b - идентификатор алгоритма (bcrypt).
# 12 - work factor (число раундов, определяющее сложность).
# Следующие символы - соль и хеш (соль генерируется автоматически и встраивается в хеш).
