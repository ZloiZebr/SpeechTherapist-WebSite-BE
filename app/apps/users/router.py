from typing import Annotated

import jwt
from fastapi import APIRouter, Body, Depends, HTTPException, status
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy import delete, select

from app.apps.users.auth import authenticate_user, create_access_token, create_refresh_token, hash_password
from app.apps.users.dependencies import CurrentUserDep
from app.core.db.dependencies import AsyncSessionDep
from app.apps.users.models import RefreshSession, User
from app.apps.users.schemas import UserCreate, UserResponse
from app.core.config import settings

router = APIRouter(
  prefix="/users",
  tags=["users"]
)


@router.post("", status_code=status.HTTP_201_CREATED)
async def create_user(user_create: UserCreate, db: AsyncSessionDep) -> UserResponse:
  """
  Регистрирует нового пользователя с ролью 'buyer' или 'seller'.
  """

  # Проверка уникальности email
  # Это нужно для того, чтобы вернуть клиенту сообщение с текстом ошибки, почему не прошла регистрация. В ином случае будет просто код ошибки 500 в бэкенде и пользователь даже не поймет почему ошибка при регистрации.
  # Для email: Mapped[str] = mapped_column(unique=True) создаётся индекс, поэтому запрос будет быстрый
  db_existing_user = await db.scalar(
    select(User).where(User.email == user_create.email)
  )
  if db_existing_user is not None:
    raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Email already registered")
  # Можно так:
  # if await db.scalar(
  #   select(
  #     exists().where(User.email == user_create.email)
  #   )
  # ):

  # Создание объекта пользователя с хешированным паролем
  db_new_user = User(
    email=user_create.email,
    hashed_password=hash_password(user_create.password.get_secret_value()),
    role=user_create.role
  )

  # Добавление в сессию и сохранение в БД
  db.add(db_new_user)
  await db.commit()
  return db_new_user


@router.post("/token")
async def login(
  form_data: Annotated[OAuth2PasswordRequestForm, Depends()],
  db: AsyncSessionDep
) -> dict:
  """
  Аутентифицирует пользователя и возвращает JWT (OAuth2 совместимые): access_token с id и role, refresh_token с id.
  В качестве username ожидается email пользователя.
  """
  user = await authenticate_user(
    form_data.username,
    form_data.password,
    db
  )

  if user is None:
    raise HTTPException(
      status_code=status.HTTP_401_UNAUTHORIZED,
      detail="Invalid credentials",
      headers={"WWW-Authenticate": "Bearer"},
    )
  access_token = create_access_token({"sub": str(user.id), "role": user.role})
  refresh_token, jti = create_refresh_token({"sub": str(user.id)})

  # Записываем сессию в базу
  db.add(RefreshSession(user_id=user.id, jti=jti))
  await db.commit()
  return {"access_token": access_token, "refresh_token": refresh_token, "token_type": "bearer"}


@router.post("/refresh")
async def refresh_token(
  refresh_token: Annotated[str, Body(embed=True)],
  db: AsyncSessionDep,
):
  """
  Обновляет access_token и refresh_token, принимая старый refresh_token в теле запроса.
  """
  credentials_exception = HTTPException(
    status_code=status.HTTP_401_UNAUTHORIZED,
    detail="Could not validate refresh token",
    headers={"WWW-Authenticate": "Bearer"},
  )

  try:
    payload = jwt.decode(
      jwt=refresh_token,
      key=settings.SECRET_KEY,
      algorithms=[settings.ALGORITHM]
    )
    user_id: str | None = payload.get("sub")
    token_type: str | None = payload.get("token_type")

    if user_id is None or token_type != "refresh":
      raise credentials_exception

  except jwt.ExpiredSignatureError:
    # refresh-токен истёк
    raise HTTPException(
      status_code=status.HTTP_401_UNAUTHORIZED,
      detail="Token expired",
      headers={"WWW-Authenticate": "Bearer"},
    )

  except jwt.PyJWTError:
    # подпись неверна или токен повреждён
    raise credentials_exception

  jti: str | None = payload.get("jti")

  stmt = select(RefreshSession).where(RefreshSession.jti == jti) # Быстрый поиск благодаря index=True
  refresh_session = await db.scalar(stmt)

  # Если токена нет в базе — значит он либо уже использован и удалён, либо это подделка.
  if not refresh_session:
    # Стратегия параноика: если кто-то пришел со старым токеном, возможно, его украли, удаляем вообще все сессии этого юзера!
    await db.execute(delete(RefreshSession).where(RefreshSession.user_id == int(user_id)))
    await db.commit()
    raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Token reuse detected! All sessions revoked.")

  # Если нашли — удаляем эту сессию
  await db.delete(refresh_session)

  # Проверяем, что пользователь существует и что он активен
  user = await db.get(User, int(user_id))
  if user is None or not user.is_active:
    await db.commit()
    raise credentials_exception

  # Генерируем новую пару
  new_access_token = create_access_token({"sub": str(user.id), "role": user.role})
  new_refresh_token, new_jti = create_refresh_token({"sub": str(user.id)}) # Ротация

  # Записываем новый jti в базу
  db.add(RefreshSession(user_id=user.id, jti=new_jti))
  await db.commit()

  return {
    "access_token": new_access_token,
    "refresh_token": new_refresh_token,
    "token_type": "bearer",
  }


@router.post("/logout")
async def logout(
  refresh_token: Annotated[str, Body(embed=True)],
  db: AsyncSessionDep
):
  """
  Аннулирует refresh-сессию в базе данных (инвалидация refresh-токена).
  """
  try:
    # Декодируем, чтобы достать jti (даже если просрочен - это ок для логаута)
    payload = jwt.decode(
      jwt=refresh_token,
      key=settings.SECRET_KEY,
      algorithms=[settings.ALGORITHM],
      options={"verify_exp": False} # Позволяем разлогиниться, даже если токен уже просрочен
    )
    jti: str | None = payload.get("jti")
  except jwt.PyJWTError:
    raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid token")

  # Удаляем сессию из базы
  await db.execute(
    delete(RefreshSession).where(RefreshSession.jti == jti)
  )
  await db.commit()

  return {"detail": "Successfully logged out from this session"}


@router.get('/me')
async def get_my_info(user: CurrentUserDep) -> UserResponse:
  return user
