from datetime import datetime

from fastapi import HTTPException, Query, status
from pydantic import BaseModel, Field, ConfigDict, model_validator
from decimal import Decimal
from typing import Annotated, Literal


class ProductResponse(BaseModel):
  """
  Модель для ответа с данными товара.
  Используется в GET-запросах.
  """
  id: Annotated[int, Field(description="Уникальный идентификатор товара")]
  name: Annotated[str, Field(description="Название товара")]
  description: Annotated[str | None, Field(description="Описание товара")] = None
  price: Annotated[Decimal, Field(description="Цена товара в рублях", gt=0, decimal_places=2)]
  image_url: Annotated[str | None, Field(description="URL изображения товара")] = None
  stock: Annotated[int, Field(description="Количество товара на складе")]
  category_id: Annotated[int, Field(description="ID категории")]
  is_active: Annotated[bool, Field(description="Активность товара")]
  created_at: Annotated[datetime, Field(description="Дата и время создания товара")]
  updated_at: Annotated[datetime, Field(description="Дата и время последнего обновления товара")]

  model_config = ConfigDict(from_attributes=True)


class ProductCreate(BaseModel):
  """
  Модель для создания и обновления товара.
  Используется в POST и PUT запросах.
  """
  name: Annotated[str, Field(
    min_length=3,
    max_length=100,
    description="Название товара (3-100 символов)"
  )]
  description: Annotated[str | None, Field(
    max_length=500,
    description="Описание товара (до 500 символов)"
  )] = None
  price: Annotated[Decimal, Field(gt=0, description="Цена товара (больше 0)", decimal_places=2)]
  image_url: Annotated[str | None, Field(max_length=200, description="URL изображения товара")] = None
  stock: Annotated[int, Field(ge=0, description="Количество товара на складе (0 или больше)")]
  category_id: Annotated[int, Field(description="ID категории, к которой относится товар")]


ProductFullUpdate = ProductCreate


class ProductList(BaseModel):
  """
  Список пагинации для товаров.
  Используется в GET-запросах.
  """
  items: Annotated[list[ProductResponse], Field(description="Товары для текущей страницы")]
  total: Annotated[int, Field(ge=0, description="Общее количество товаров")]
  page: Annotated[int, Field(ge=1, description="Номер текущей страницы")]
  page_size: Annotated[int, Field(ge=1, le=50, description="Количество элементов на странице")]

  # model_config = ConfigDict(from_attributes=True) # Необязательно


class ProductFilterParams(BaseModel):
  page: Annotated[int, Query(ge=1)] = 1
  page_size: Annotated[int, Query(ge=1, le=50)] = 5
  category_id: Annotated[
    int | None,
    Query(description="ID категории (для фильтрации)")
  ] = None
  search: Annotated[
    str | None, Query(min_length=1, description="Поиск по полям name/description")
  ] = None
  min_price: Annotated[
    Decimal | None,
    Query(ge=0, max_digits=10, decimal_places=2, description="Минимальная цена товара (для фильтрации)")
  ] = None
  max_price: Annotated[
    Decimal | None,
    Query(ge=0, max_digits=10, decimal_places=2, description="Максимальная цена товара (для фильтрации)")
  ] = None
  in_stock: Annotated[
    bool | None,
    Query(description="true — только товары в наличии, false — только без остатка (для фильтрации)")
  ] = None
  seller_id: Annotated[
    int | None,
    Query(description="ID продавца (для фильтрации)")
  ] = None
  sort_by_date: Annotated[
    Literal["newest", "oldest"] | None, # Можно так: str + pattern
    Query(description="Сортировка по дате создания: newest (сначала новые) или oldest (сначала старые)")
  ] = None

  # Проверка логики min_price <= max_price
  @model_validator(mode="after")
  def check_price_range(self) -> "ProductFilterParams":
    if self.min_price is not None and self.max_price is not None and self.min_price > self.max_price:
      raise HTTPException(
        status_code=status.HTTP_400_BAD_REQUEST,
        detail="min_price не может быть больше max_price",
      )
    return self
