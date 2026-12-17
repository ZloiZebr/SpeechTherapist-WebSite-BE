from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from app.apps.users.dependencies import CurrentAdminDep, CurrentUserDep
from app.core.db.dependencies import AsyncSessionDep
from app.apps.users.models import User
from app.apps.services.utils import create_user_service
from app.apps.booking.models import Booking, BookingStatus
from app.apps.services.models import BaseService, UserService
from app.apps.services.schemas import (
  AddUserService,
  BaseServiceCreate,
  BaseServiceResponse,
  BaseServiceUpdate,
  BaseServiceFullUpdate,
  UserServiceResponse,
  BaseServicesFilterParams,
  UserServiceFilterParams,
)

router = APIRouter(prefix="/services", tags=["services"])


# ==========================================
# ЭНДПОИНТЫ ДЛЯ БАЗОВЫХ УСЛУГ
# ==========================================


# создание базовой услуги
# защищенный эндпоинт (только админ)
@router.post("/base", status_code=status.HTTP_201_CREATED)
async def create_base_service(
  data: BaseServiceCreate,
  db: AsyncSessionDep,
  _: CurrentAdminDep,
) -> BaseServiceResponse:
  """
  Создает новую базовую услугу.
  """
  new_service = BaseService(**data.model_dump())
  db.add(new_service)
  await db.commit()
  await db.refresh(new_service)
  return new_service


# получение всех базовых услуг (при необходимости фильтрация по активности)
# публичный эндпоинт
@router.get("/base")
async def get_all_base_services(
  params: Annotated[BaseServicesFilterParams, Depends()],
  db: AsyncSessionDep,
) -> list[BaseServiceResponse]:
  """
  Возвращает список базовых услуг. Фильтр is_active — опциональный.
  """
  stmt = select(BaseService)
  if params.is_active is not None:
    stmt = stmt.where(BaseService.is_active == params.is_active)

  base_services = (await db.scalars(stmt)).all()
  return list(base_services)


# получение базовой услуги по id (только активные)
# публичный эндпоинт
@router.get("/base/{service_id}")
async def get_base_service_by_id(
  service_id: int,
  db: AsyncSessionDep,
) -> BaseServiceResponse:
  """
  Возвращает активную базовую услугу по её ID.
  """
  base_service_db = await db.scalar(
    select(BaseService).where(
      BaseService.id == service_id,
      BaseService.is_active,
    )
  )
  if base_service_db is None:
    raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Base service is not found or inactive")
  return base_service_db


# удаление базовой услуги по id (мягкое: деактивация)
# защищенный эндпоинт (только админ)
@router.delete("/base/{service_id}")
async def delete_base_service(
  service_id: int,
  db: AsyncSessionDep,
  _: CurrentAdminDep,
) -> dict:
  """
  Деактивирует базовую услугу, если пользователь администратор.
  """
  base_service_db = await db.scalar(
    select(BaseService).where(
      BaseService.id == service_id,
      BaseService.is_active,
    )
  )
  if base_service_db is None:
    raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Base service is not found or inactive")

  base_service_db.is_active = False
  await db.commit()
  return {"status": "success", "message": "Base service marked as inactive"}


# полное обновление базовой услуги по id
# защищенный эндпоинт (только админ)
@router.put("/base/{service_id}")
async def update_base_service_full(
  service_id: int,
  base_service_full_update: BaseServiceFullUpdate,
  db: AsyncSessionDep,
  _: CurrentAdminDep,
) -> BaseServiceResponse:
  """
  Полностью обновляет базовую услугу по её ID.
  """
  base_service_db = await db.scalar(
    select(BaseService).where(BaseService.id == service_id)
  )
  if base_service_db is None:
    raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Base service is not found")

  for field, value in base_service_full_update.model_dump().items():
    setattr(base_service_db, field, value)

  await db.commit()
  await db.refresh(base_service_db)
  return base_service_db


# частичное обновление базовой услуги по id
# защищенный эндпоинт (только админ)
@router.patch("/base/{service_id}")
async def update_base_service(
  service_id: int,
  base_service_update: BaseServiceUpdate,
  db: AsyncSessionDep,
  _: CurrentAdminDep,
) -> BaseServiceResponse:
  """
  Частично обновляет базовую услугу по её ID (меняются только переданные поля).
  """
  base_service_db = await db.scalar(
    select(BaseService).where(BaseService.id == service_id)
  )
  if base_service_db is None:
    raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Base service is not found")

  for field, value in base_service_update.model_dump(exclude_unset=True).items():
    setattr(base_service_db, field, value)

  await db.commit()
  await db.refresh(base_service_db)
  return base_service_db


# ==========================================
# ЭНДПОИНТЫ ДЛЯ УСЛУГ ПОЛЬЗОВАТЕЛЕЙ
# ==========================================


# добавление услуги текущему пользователю
# защищенный эндпоинт
@router.post("/user", status_code=status.HTTP_201_CREATED)
async def add_service_to_self(
  add_service_to_user: AddUserService,
  db: AsyncSessionDep,
  current_user: CurrentUserDep,
) -> UserServiceResponse:
  """
  Добавляет базовую услугу текущему пользователю
  с фиксацией цены и количества занятий.
  """
  base_service_db = await db.scalar(
    select(BaseService).where(
      BaseService.id == add_service_to_user.service_id,
      BaseService.is_active,
    )
  )
  if base_service_db is None:
    raise HTTPException(status.HTTP_400_BAD_REQUEST, "Base service is not found or inactive")
  return await create_user_service(db, base_service_db, current_user.id)


# добавление услуги конкретному пользователю (оформление договора/абонемента)
# защищенный эндпоинт (только админ)
@router.post("/user/{user_id}", status_code=status.HTTP_201_CREATED)
async def add_service_to_user(
  user_id: int,
  add_service_to_user: AddUserService,
  db: AsyncSessionDep,
  _: CurrentAdminDep,
) -> UserServiceResponse:
  """
  Оформляет базовую услугу произвольному пользователю
  с фиксацией цены и количества занятий.
  """
  user_db = await db.get(User, user_id)
  if user_db is None:
    raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Пользователь не найден")

  base_service_db = await db.scalar(
      select(BaseService).where(
        BaseService.id == add_service_to_user.service_id,
        BaseService.is_active,
      )
    )
  if base_service_db is None:
    raise HTTPException(status.HTTP_400_BAD_REQUEST, "Base service is not found or inactive")
  return await create_user_service(db, base_service_db, user_id)


# услуги текущего пользователя
# защищенный эндпоинт
@router.get("/user/me", response_model=list[UserServiceResponse])
async def get_my_services(
    filters: Annotated[UserServiceFilterParams, Depends()],
    db: AsyncSessionDep,
    current_user: CurrentUserDep,
) -> list[UserServiceResponse]:
  """
  Возвращает услуги текущего пользователя.
  Фильтр only_available — только услуги с остатком занятий.
  """
  stmt = (
    select(UserService)
    .where(UserService.user_id == current_user.id)
    .order_by(UserService.purchased_at.desc())
  )
  if filters.only_available:
    stmt = stmt.where(UserService.remaining_quantity > 0)

  user_services = (await db.scalars(stmt)).all()
  return list(user_services)


# все услуги конкретного пользователя
# защищенный эндпоинт (только админ)
@router.get("/user/{user_id}", response_model=list[UserServiceResponse])
async def get_user_services(
  user_id: int,
  filters: Annotated[UserServiceFilterParams, Depends()],
  db: AsyncSessionDep,
  _: CurrentAdminDep,
) -> list[UserServiceResponse]:
  """
  Возвращает услуги конкретного пользователя.
  Фильтр only_available — только услуги с остатком занятий.
  """
  stmt = (
    select(UserService)
    .where(UserService.user_id == user_id)
    .order_by(UserService.purchased_at.desc())
  )
  if filters.only_available:
    stmt = stmt.where(UserService.remaining_quantity > 0)

  user_services = (await db.scalars(stmt)).all()
  return list(user_services)

# удаление оформленной услуги текущим пользователем
# защищенный эндпоинт
@router.delete("/user/{user_service_id}", status_code=status.HTTP_200_OK)
async def delete_user_service(
  user_service_id: int,
  current_user: CurrentUserDep,
  db: AsyncSessionDep,
) -> dict:
  """
  Удаляет оформленную услугу текущего пользователя.
  Запрещено при активных бронированиях (pending/confirmed).
  """
  user_service_db = await db.scalar(
    select(UserService).where(
      UserService.id == user_service_id,
      UserService.user_id == current_user.id,
    )
  )
  if user_service_db is None:
    raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Услуга не найдена")

  active_booking = await db.scalar(
    select(Booking).where(
      Booking.user_service_id == user_service_db.id,
      Booking.status.in_([BookingStatus.PENDING, BookingStatus.CONFIRMED]),
    )
  )
  if active_booking is not None:
    raise HTTPException(
      status_code=status.HTTP_409_CONFLICT,
      detail="Сначала отмените активные бронирования по этой услуге",
    )

  await db.delete(user_service_db)
  await db.commit()
  return {"detail": "Услуга удалена"}