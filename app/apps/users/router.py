from datetime import date
from typing import Annotated

import jwt
from fastapi import APIRouter, Body, Depends, HTTPException, status
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy import delete, func, select
from sqlalchemy.orm import selectinload

from app.apps.users.auth import authenticate_user, create_access_token, create_refresh_token, hash_password, verify_password
from app.apps.users.dependencies import CurrentAdminDep, CurrentUserDep
from app.core.db.dependencies import AsyncSessionDep
from app.apps.users.models import RefreshSession, User, Child
from app.apps.users.schemas import (
    AdminRoleUpdate,
    AdminUserStatusUpdate,
    UserAdminResponse,
    UserCreate,
    UserResponse,
    UserProfileUpdate,
    PasswordChange,
    ChildCreate,
    ChildResponse,
    ChildUpdate,
)
from app.core.config import settings


router = APIRouter(
  prefix="/users",
  tags=["users"]
)


# ── Администрирование пользователей ──

# список всех пользователей с детьми (только админ)
@router.get("", response_model=list[UserAdminResponse])
async def get_all_users(
    db: AsyncSessionDep,
    _: CurrentAdminDep,
) -> list[UserAdminResponse]:
    users = (
        await db.scalars(
            select(User)
            .options(selectinload(User.children))  # иначе children не подгрузятся в async-сессии
            .order_by(User.id)
        )
    ).all()
    return list(users)


# назначение / снятие роли администратора (только админ)
@router.patch("/{user_id}/role", response_model=UserResponse)
async def update_user_role(
    user_id: int,
    role_update: AdminRoleUpdate,
    current_admin: CurrentAdminDep,
    db: AsyncSessionDep,
) -> UserResponse:
    """
    Назначает или снимает роль администратора. Доступно только администраторам.
    """
    if user_id == current_admin.id:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Нельзя менять собственную роль")

    user = await db.get(User, user_id)
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Пользователь не найден",
        )

    # Защита от снятия прав с последнего админа
    if user.role == "admin" and role_update.role != "admin":
        admin_count = await db.scalar(
            select(func.count()).select_from(User).where(User.role == "admin")
        )
        if admin_count <= 1:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Нельзя снять роль с последнего администратора",
            )

    user.role = role_update.role
    await db.commit()
    await db.refresh(user)
    return user


# блокировка / разблокировка (только админ)
@router.patch("/{user_id}/status", response_model=UserResponse)
async def set_user_status(
    user_id: int,
    status_update: AdminUserStatusUpdate,
    current_admin: CurrentAdminDep,
    db: AsyncSessionDep,
) -> UserResponse:
    """
    Блокирует (is_active=False) или разблокирует (is_active=True) пользователя.
    При блокировке все refresh-сессии аннулируются.
    """
    if user_id == current_admin.id:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Нельзя менять статус самому себе")

    user = await db.get(User, user_id)
    if user is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Пользователь не найден")
    if user.role == "admin":
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Администратора нельзя заблокировать этим эндпоинтом")

    user.is_active = status_update.is_active
    if not status_update.is_active:
        # аннулируем refresh-сессии, чтобы заблокированный не остался в системе
        await db.execute(delete(RefreshSession).where(RefreshSession.user_id == user.id))
    await db.commit()
    await db.refresh(user)
    return user


# ── Регистрация и аутентификация ──

@router.post("", status_code=status.HTTP_201_CREATED)
async def create_user(user_create: UserCreate, db: AsyncSessionDep) -> UserResponse:
  """Регистрирует нового пользователя с ролью 'client'."""

  db_existing_user = await db.scalar(
    select(User).where(User.email == user_create.email)
  )
  if db_existing_user is not None:
    raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Email already registered")

  # Создание объекта пользователя с хешированным паролем
  db_new_user = User(
    email=user_create.email,
    hashed_password=hash_password(user_create.password.get_secret_value()),
    name=user_create.name,
    surname=user_create.surname,
    role="client"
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
  Аутентифицирует пользователя и возвращает JWT (OAuth2 совместимые).
  В качестве username ожидается email пользователя.
  """
  db_user = await db.scalar(select(User).where(User.email == form_data.username))

  if db_user is None:
    raise HTTPException(
      status_code=status.HTTP_404_NOT_FOUND,
      detail="Пользователь с таким email не зарегистрирован",
    )

  if not verify_password(form_data.password, db_user.hashed_password):
    raise HTTPException(
      status_code=status.HTTP_401_UNAUTHORIZED,
      detail="Неверно введён пароль",
    )

  if not db_user.is_active:
    raise HTTPException(
      status_code=status.HTTP_403_FORBIDDEN,
      detail="Аккаунт заблокирован",
    )

  access_token = create_access_token({"sub": str(db_user.id), "role": db_user.role})
  refresh_token, jti = create_refresh_token({"sub": str(db_user.id)})

  db.add(RefreshSession(user_id=db_user.id, jti=jti))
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

  stmt = select(RefreshSession).where(RefreshSession.jti == jti)  # Быстрый поиск благодаря index=True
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
  new_refresh_token, new_jti = create_refresh_token({"sub": str(user.id)})  # Ротация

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
      options={"verify_exp": False}  # Позволяем разлогиниться, даже если токен уже просрочен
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


# ── Создание администратора ──

@router.post("/admins", status_code=status.HTTP_201_CREATED, response_model=UserResponse)
async def create_admin(
  user_create: UserCreate,
  _: CurrentAdminDep,
  db: AsyncSessionDep,
) -> UserResponse:
  """
  Создаёт нового пользователя с ролью 'admin'. Доступно только администраторам.
  """
  existing = await db.scalar(select(User).where(User.email == user_create.email))
  if existing is not None:
    raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Email already registered")

  db_new_user = User(
    email=user_create.email,
    hashed_password=hash_password(user_create.password.get_secret_value()),
    name=user_create.name,
    surname=user_create.surname,
    role="admin",
  )
  db.add(db_new_user)
  await db.commit()
  await db.refresh(db_new_user)
  return db_new_user


# ── Личный кабинет ──

@router.get('/me', response_model=UserResponse)
async def get_my_info(user: CurrentUserDep) -> UserResponse:
  return user


# изменение своего профиля
@router.patch("/me", response_model=UserResponse)
async def update_my_profile(
  profile_update: UserProfileUpdate,  # name, surname — опциональные
  current_user: CurrentUserDep,
  db: AsyncSessionDep,
) -> UserResponse:
  """
  Меняет имя и фамилию текущего пользователя. Email и роль менять нельзя.
  """
  for field, value in profile_update.model_dump(exclude_unset=True).items():
    setattr(current_user, field, value)
  await db.commit()
  await db.refresh(current_user)
  return current_user


# смена пароля
@router.post("/me/password")
async def change_password(
  password_change: PasswordChange,  # old_password, new_password
  current_user: CurrentUserDep,
  db: AsyncSessionDep,
) -> dict:
  """
  Меняет пароль после проверки старого. Все refresh-сессии аннулируются.
  """
  if not verify_password(password_change.old_password, current_user.hashed_password):
    raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Неверный текущий пароль")

  current_user.hashed_password = hash_password(password_change.new_password)
  await db.execute(delete(RefreshSession).where(RefreshSession.user_id == current_user.id))
  await db.commit()
  return {"status": "success", "message": "Пароль изменен, войдите заново"}


# ── Дети текущего пользователя ──

@router.get("/me/children", response_model=list[ChildResponse])
async def get_my_children_list(
    current_user: CurrentUserDep,
    db: AsyncSessionDep,
) -> list[ChildResponse]:
    """Возвращает всех детей текущего пользователя."""
    children = (
        await db.scalars(
            select(Child)
            .where(Child.parent_id == current_user.id)
            .order_by(Child.birth_date)
        )
    ).all()
    return list(children)


@router.post("/me/children", response_model=ChildResponse, status_code=status.HTTP_201_CREATED)
async def create_child(
    child_create: ChildCreate,
    current_user: CurrentUserDep,
    db: AsyncSessionDep,
) -> ChildResponse:
    """Добавляет ребёнка текущему пользователю."""
    if child_create.birth_date > date.today():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Дата рождения не может быть в будущем",
        )

    child = Child(
        parent_id=current_user.id,
        name=child_create.name,
        surname=child_create.surname,
        birth_date=child_create.birth_date,
    )
    db.add(child)
    await db.commit()
    await db.refresh(child)
    return child


@router.patch("/me/children/{child_id}", response_model=ChildResponse)
async def update_child(
    child_id: int,
    child_update: ChildUpdate,
    current_user: CurrentUserDep,
    db: AsyncSessionDep,
) -> ChildResponse:
    """Меняет данные ребёнка. Доступно только родителю этого ребёнка."""
    child = await db.get(Child, child_id)
    if child is None or child.parent_id != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Ребёнок не найден",
        )

    for field, value in child_update.model_dump(exclude_unset=True).items():
        setattr(child, field, value)
    await db.commit()
    await db.refresh(child)
    return child


@router.delete("/me/children/{child_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_child(
    child_id: int,
    current_user: CurrentUserDep,
    db: AsyncSessionDep,
):
    """Удаляет ребёнка. Доступно только родителю этого ребёнка."""
    child = await db.get(Child, child_id)
    if child is None or child.parent_id != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Ребёнок не найден",
        )
    await db.delete(child)
    await db.commit()
