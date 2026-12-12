from typing import Annotated

import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer

from app.core.config import settings
from app.core.db.dependencies import AsyncSessionDep
from app.apps.users.models import User

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="users/token")


async def get_current_user(
  access_token: Annotated[str, Depends(oauth2_scheme)],
  db: AsyncSessionDep,
) -> User:
  try:
    payload = jwt.decode(
      jwt=access_token,
      key=settings.SECRET_KEY,
      algorithms=[settings.ALGORITHM]
    )
  except jwt.ExpiredSignatureError:
    raise HTTPException(
      status_code=status.HTTP_401_UNAUTHORIZED,
      detail="Token expired",
      headers={"WWW-Authenticate": "Bearer"},
    )
  except jwt.InvalidTokenError:
    raise HTTPException(
      status_code=status.HTTP_401_UNAUTHORIZED,
      detail="Invalid token",
      headers={"WWW-Authenticate": "Bearer"},
    )

  user_id: str | None = payload.get("sub")
  token_type: str | None = payload.get("token_type")

  # Проверяем, что это именно access, а не refresh
  if token_type != "access":
    raise HTTPException(
      status_code=status.HTTP_401_UNAUTHORIZED,
      detail="Invalid token type",
      headers={"WWW-Authenticate": "Bearer"},
    )

  if not user_id:
    raise HTTPException(
      status_code=status.HTTP_401_UNAUTHORIZED,
      detail="Invalid token payload",
      headers={"WWW-Authenticate": "Bearer"},
    )

  user = await db.get(User, int(user_id)) # Здесь нельзя is_active == True писать
  if not user or not user.is_active:
    raise HTTPException(
      status_code=status.HTTP_401_UNAUTHORIZED,
      detail="User not found",
      headers={"WWW-Authenticate": "Bearer"},
    )
  return user

CurrentUserDep = Annotated[User, Depends(get_current_user)]


async def get_current_admin(current_user: CurrentUserDep) -> User:
  """
  Ограничивает доступ: только для пользователей с ролью 'admin'.
  """
  if current_user.role != "admin":
    raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Only administrators can perform this action")
  return current_user

CurrentAdminDep = Annotated[User, Depends(get_current_admin)]

oauth2_scheme_optional = OAuth2PasswordBearer(tokenUrl="users/token", auto_error=False)


async def get_current_user_optional(
  access_token: Annotated[str | None, Depends(oauth2_scheme_optional)],
  db: AsyncSessionDep,
) -> User | None:
  """
  Мягкая аутентификация: возвращает пользователя, если токен валиден,
  иначе None (гость). Никогда не бросает 401 сама.
  """
  if access_token is None:
    return None

  try:
    payload = jwt.decode(
      jwt=access_token,
      key=settings.SECRET_KEY,
      algorithms=[settings.ALGORITHM]
    )
  except jwt.PyJWTError:
    return None  # битый или просроченный токен = просто гость, не ошибка

  user_id: str | None = payload.get("sub")
  token_type: str | None = payload.get("token_type")

  if token_type != "access" or not user_id:
    return None

  user = await db.get(User, int(user_id))
  if not user or not user.is_active:
    return None
  return user

CurrentUserOptionalDep = Annotated[User | None, Depends(get_current_user_optional)]