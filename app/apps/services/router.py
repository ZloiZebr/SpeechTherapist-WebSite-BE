from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

# Поправьте пути импорта под структуру вашего проекта:
from app.apps.users.dependencies import CurrentAdminDep, CurrentUserDep
from app.core.db.dependencies import AsyncSessionDep
from app.apps.users.models import User
from .models import BaseService, UserService
from .schemas import (
    AddUserService,
    BaseServiceCreate,
    BaseServiceResponse,
    BaseServiceUpdate,
    BaseServiceFullUpdate,
    UserServiceResponse,
    BaseServicesFilterParams,
)

router = APIRouter(prefix="/services", tags=["services"])



# ЭНДПОИНТЫ ДЛЯ БАЗОВЫХ УСЛУГ


#создание базовой услуги админом
#защищенный эндпоинт. (только админ)
@router.post("/base",status_code=status.HTTP_201_CREATED)
async def create_base_service(data: BaseServiceCreate, db: AsyncSessionDep, _: CurrentAdminDep)-> BaseServiceResponse:
    new_service = BaseService(**data.model_dump())
    db.add(new_service)
    await db.commit()
    await db.refresh(new_service)
    return new_service


#получение базовых услуг (при необходимости активные или неактивные)
#публичный эндпоинт
@router.get("/base")
async def get_all_base_services(db:AsyncSessionDep, params: Annotated[BaseServicesFilterParams, Depends()])-> list[BaseServiceResponse]:
    filters = []
    if params.is_active is not None:
      filters.append(BaseService.is_active == params.is_active)
    stmt = (
        select(BaseService)
        .where(*filters)
    )
    result = await db.scalars(stmt)
    return result.all()


#получение базовой услуги по id  только активные.
#публичный эндпоинт
@router.get("/base/{service_id}")
async def get_base_service_by_id(service_id: int,db:AsyncSessionDep)-> BaseServiceResponse:
    base_service_db = await db.scalar(
        select(BaseService).where(
            BaseService.id == service_id,
            BaseService.is_active == True
       )
    )
    if not base_service_db:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Base service is not found")
    return base_service_db


#удаление базовой услуги по id
#защищенный эндпоинт (только админ)
@router.delete("/base/{service_id}")
async def delete_base_service(service_id: int, db: AsyncSessionDep, current_user: CurrentAdminDep, _: CurrentAdminDep) -> dict:
    """
    Удаляет базовую услугу по его ID (делает неактивной), если пользователь администратор.
    """
    base_service_db = await db.scalar(
        select(BaseService).where(
            BaseService.id == service_id,
            BaseService.is_active == True
        )
    ) 
    if base_service_db is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Base service is not found  or inactive")

    base_service_db.is_active = False
    await db.commit()
    return {"status": "success", "message": "Base service marked as inactive"}


#полное обновление базовой услуги по id
#защищенный эндпоинт (только админ)
@router.put("/base/{product_id}")
async def update_product(
    service_id: int,
    base_service_full_update: BaseServiceFullUpdate,
    db: AsyncSessionDep,
    _: CurrentAdminDep
) -> BaseServiceResponse:
    """
    Обновляет базовую услугу по ее ID.
    """
    base_service_db = await db.scalar(
        select(BaseService).where(
            BaseService.id == service_id
        )
    )
    if base_service_db is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Base service is not found")

    await db.execute(
        update(BaseService).where(
        BaseService.id == service_id
        ).values(**base_service_full_update.model_dump())
    )
    await db.commit()
    await db.refresh(base_service_db)
    return base_service_db

# ДОДЕЛАТЬ ЧАСТИЧНОЕ ОБНОВЛЕНИЕ
#частичное обновление базовой услуги по id
#защищенный эндпоинт (только админ)
# @router.patch("/base/{service_id}")
# async def update_base_service(
#     service_id: int,
#     base_service_update: BaseServiceUpdate,
#     db: AsyncSessionDep,
#     _: CurrentAdminDep
# ) -> BaseServiceResponse:

#     service = await db.scalar(
#     select(BaseService).where(
#       BaseService.id == service_id,
#       BaseService.is_active == True
#     )
#   )
#     if not service:
#         raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Базовая услуга не найдена")

#     await db.commit()
#     await db.refresh(service)
#     return service


# ==========================================
# ЭНДПОИНТЫ ДЛЯ УСЛУГ ПОЛЬЗОВАТЕЛЕЙ
# ==========================================

# добавление услуги зарегистрированным пользователем самостоятельно
#защищенный эндпоинт

@router.post("/user", status_code=status.HTTP_201_CREATED)
async def create_product(
  add_service_to_user: AddUserService,
  db: AsyncSessionDep,
  current_user: CurrentUserDep
) -> UserServiceResponse:
  """
  Добавляет базовую услугу зарегистрированному пользователю.
  """
  user_service_db = await db.scalar(
        select(BaseService).where(
              BaseService.id == AddUserService.service_id,
              BaseService.is_active == True
          )
  )
  if user_service_db is None:
    raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Base service is not found or inactive")

  new_user_service_db = AddUserService(
      **add_service_to_user.model_dump(),
        fixed_price=user_service_db.price,
        total_quantity=user_service_db.quantity,
        remaining_quantity= user_service_db.quantity,
        user_id=current_user.id)
  db.add(new_user_service_db)
  await db.commit()
  return new_user_service_db


# добавление услуги админом вручную порльзователю
#защищенный эндпоинт

# @router.post(
#     "/user",
#     response_model=UserServiceResponse,
#     status_code=status.HTTP_201_CREATED,
#     summary="Добавить услугу пользователю (оформление договора/абонемента)",
# )
# async def add_service_to_user(
#     data: AddUserService,
#     db: AsyncSessionDep,
# ):
#     # 1. Проверяем, существует ли пользователь
#     user = await db.get(User, data.user_id)
#     if not user:
#         raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Пользователь не найден")

#     # 2. Проверяем, существует ли базовая услуга и активна ли она
#     base_service = await db.get(BaseService, data.service_id)
#     if not base_service:
#         raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Базовая услуга не найдена")
#     if not base_service.is_active:
#         raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Данная услуга больше не предоставляется")

#     # 3. Формируем запись с автоматической фиксацией цены и количества
#     service_data = data.model_dump(exclude_none=True)
#     new_user_service = UserService(
#         **service_data,
#         fixed_price=base_service.price,
#         total_quantity=base_service.quantity,
#         remaining_quantity=base_service.quantity,
#     )

#     db.add(new_user_service)
#     await db.commit()

#     # 4. Загружаем созданную запись вместе со связанной моделью BaseService для ответа
#     query = (
#         select(UserService)
#         .options(selectinload(UserService.service))
#         .where(UserService.id == new_user_service.id)
#     )
#     result = await db.execute(query)
#     return result.scalar_one()


# @router.get(
#     "/user/{user_id}",
#     response_model=list[UserServiceResponse],
#     summary="Получить все услуги конкретного пользователя",
# )
# async def get_user_services(
#     user_id: int,
#     only_available: bool = False,
#     db: AsyncSessionDep,
# ):
#     query = (
#         select(UserService)
#         .options(selectinload(UserService.service))
#         .where(UserService.user_id == user_id)
#         .order_by(UserService.purchased_at.desc())
#     )
#     if only_available:
#         query = query.where(UserService.remaining_quantity > 0)

#     result = await db.execute(query)
#     return result.scalars().all()
