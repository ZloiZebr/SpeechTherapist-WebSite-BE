from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

# Поправьте пути импорта под структуру вашего проекта:
from app.core.db.dependencies import AsyncSessionDep
from apps.users.models import User
from .models import BaseService, UserService
from .schemas import (
    AddUserService,
    BaseServiceCreate,
    BaseServiceResponse,
    BaseServiceUpdate,
    UserServiceResponse,
    BaseServicesFilterParams,
)

router = APIRouter(prefix="/services", tags=["Услуги"])



# ЭНДПОИНТЫ ДЛЯ БАЗОВЫХ УСЛУГ


#создание базовой услуги админом
#защищенный эндпоинт.
@router.post("/base",status_code=status.HTTP_201_CREATED)
async def create_base_service(
    data: BaseServiceCreate,
    db: AsyncSessionDep,
)-> BaseServiceResponse:
    new_service = BaseService(**data.model_dump())
    db.add(new_service)
    await db.commit()
    await db.refresh(new_service)
    return new_service

#получение базовых услуг (при необходимости активные или неактивные)
#публичный эндпоинт
@router.get("/base-services")
async def get_all_base_services(
    db:AsyncSessionDep,
    params: Annotated[BaseServicesFilterParams, Depends()],
)-> list[BaseServiceResponse]:
    filters = []
    if params.is_active is not None:
      filters.append(BaseService.is_active == params.is_active)
    stmt = (
        select(BaseService)
        .where(*filters)
    )
    result = await db.scalars(stmt)
    return result.all()





# @router.patch(
#     "/base/{service_id}",
#     response_model=BaseServiceResponse,
#     summary="Обновить базовую услугу (для админа)",
# )
# async def update_base_service(
#     service_id: int,
#     data: BaseServiceUpdate,
#     db: AsyncSessionDep,
# ):
#     service = await db.get(BaseService, service_id)
#     if not service:
#         raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Базовая услуга не найдена")

#     for key, value in data.model_dump(exclude_unset=True).items():
#         setattr(service, key, value)

#     await db.commit()
#     await db.refresh(service)
#     return service


# # ==========================================
# # ЭНДПОИНТЫ ДЛЯ УСЛУГ ПОЛЬЗОВАТЕЛЕЙ
# # ==========================================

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
