from datetime import datetime, date

from fastapi import HTTPException, Query, status
from pydantic import BaseModel, Field, ConfigDict, model_validator
from decimal import Decimal
from typing import Annotated, Literal


class BaseServiceCreate(BaseModel):
  """
  Модель для создания базовой предоставляемой услуги.
  """
  name: Annotated[str, Field(
    min_length=3,
    max_length=100,
    description="Название услуги (3-100 символов)"
  )]
  description: Annotated[str, Field(description="Описание услуги")]
  price: Annotated[Decimal, Field(description="Цена услуги в рублях", gt=0, decimal_places=2)]
  duration_minutes: Annotated[int, Field(description="Продолжительность оказания услуги в минутах")]
  quantity: Annotated[int, Field(gt=0,description="По умолчанию = 1, для абонементов указать количество услуг в абонементе")]
  is_active: Annotated[bool, Field(description="Доступность услуги")]

  model_config = ConfigDict(from_attributes=True)

class BaseServiceResponse(BaseModel):
  """
  Модель для  ответа с данными базовой предоставляемой услуги.
  """
  id: Annotated[int, Field(description="Уникальный идентификатор услуги")]
  name: Annotated[str, Field(description="Наименование услуги")]
  description: Annotated[str, Field(description="Описание услуги")]
  price: Annotated[Decimal, Field(description="Цена услуги в рублях", gt=0, decimal_places=2)]
  duration_minutes: Annotated[int, Field(description="Продолжительность оказания услуги в минутах")]
  quantity: Annotated[int, Field(gt=0,description="По умолчанию = 1, для абонементов указать количество услуг в абонементе")]
  is_active: Annotated[bool, Field(description="Доступность услуги")]

  model_config = ConfigDict(from_attributes=True)

BaseServiceFullUpdate = BaseServiceCreate #Модель для полного обновления базовой предоставляемой услуги.
BaseServiceUpdate = BaseServiceCreate #Модель для частичного обновления базовой предоставляемой услуги.

class AddUserService(BaseModel):
    """
    Схема для добавления услуги пользователю.
    """
    user_id: Annotated[int, Field(gt=0, description="Уникальный идентификатор пользователя")]
    service_id: Annotated[int, Field(gt=0, description="Уникальный идентификатор базовой услуги")]
    purchased_at: Annotated[
        datetime | None,
        Field(default=None, description="Дата заключения договора (опционально, по умолчанию — текущее время)")
    ]



class UserServiceResponse(BaseModel):
    """
    Схема для ответа имеющихся услуг пользователя.
    """
    id: Annotated[int, Field(description="Идентификатор записи об услуге пользователя")]
    user_id: Annotated[int, Field(description="Уникальный идентификатор пользователя")]
    service_id: Annotated[int, Field(description="Уникальный идентификатор базовой услуги")]
    purchased_at: Annotated[datetime, Field(description="Дата заключения договора")]
    fixed_price: Annotated[Decimal, Field(description="Зафиксированная стоимость услуги")]
    total_quantity: Annotated[int, Field(gt=0,description="Общее количество занятий по услуге")]
    remaining_quantity: Annotated[int, Field(description="Доступный остаток занятий")]

    model_config = ConfigDict(from_attributes=True)

class BaseServicesFilterParams(BaseModel):
  is_active: Annotated[
    bool | None,
    Query(description="true — только активные услуги, false — недоступные услуги")
  ] = None

class UserServiceFilterParams(BaseModel):
  only_available: bool = False  # True — только абонементы с остатком занятий