from decimal import Decimal
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import func, select, update

from app.apps.users.dependencies import CurrentSellerDep
from app.core.db.dependencies import AsyncSessionDep
# from app.apps.categories.models import Category
# from app.apps.products.models import Product
# from app.apps.products.schemas import (
#   ProductCreate,
#   ProductFilterParams,
#   ProductFullUpdate,
#   ProductList,
#   ProductResponse,
# )

# Создаём маршрутизатор для товаров
router = APIRouter(
  prefix="/products",
  tags=["products"],
)


@router.get("")
async def get_products(
  db: AsyncSessionDep,
  params: Annotated[ProductFilterParams, Depends()], # FastAPI видит Depends(), заходит в нашу Pydantic-схему и смотрит на её поля, видит там Query, и берет их из URL.
) -> ProductList:
  """
  Возвращает список всех товаров с поддержкой фильтров, пагинации и поиска.
  """
  # Формируем список фильтров
  filters = [Product.is_active == True, Category.is_active == True]

  if params.category_id is not None:
    filters.append(Product.category_id == params.category_id)
  if params.search is not None:
    search_value = params.search.strip()
    if search_value:
      filters.append(Product.name.icontains(search_value) | Product.description.icontains(search_value)) # Можно так: filters.append(ProductModel.name.ilike(f"%{search_value}%"))
  # Не все СУБД поддерживают ILIKE, более универсальный подход:
  # if params.search is not None:
  #   search_value = params.search.strip().lower()
  #   if search_value:
  #     filters.append(func.lower(ProductModel.name).contains(search_value)) # Можно так: filters.append(func.lower(ProductModel.name).like(f"%{search_value}%"))
  if params.min_price is not None:
    filters.append(Product.price >= params.min_price)
  if params.max_price is not None:
    filters.append(Product.price <= params.max_price)
  if params.in_stock is not None:
    filters.append(Product.stock > 0 if params.in_stock else Product.stock == 0)
  if params.seller_id is not None:
    filters.append(Product.seller_id == params.seller_id)

  # Подсчёт общего количества с учётом фильтров
  total_stmt = (
    select(func.count())
    .select_from(Product)
    .join(Category)
    .where(*filters)
  )
  total = await db.scalar(total_stmt)

  # Формируем логику сортировки
  if params.sort_by_date == "oldest":
    sort_order = Product.created_at.asc() # Можно без .asc()
  elif params.sort_by_date == "newest":
    sort_order = Product.created_at.desc()
  else:
    # Если в URL ничего не передали (None)
    sort_order = Product.id.asc() # Можно без .asc() # Можно указать .desc() - обычно в магазинах ID тоже по убыванию (новое сверху)

  # Выборка товаров с фильтрами и пагинацией
  products_stmt = (
    select(Product)
    .join(Category)
    .where(*filters)
    .order_by(sort_order)
    .offset((params.page - 1) * params.page_size)
    .limit(params.page_size)
  )
  items = (await db.scalars(products_stmt)).all()
  return {
    "items": items,
    "total": total,
    "page": params.page,
    "page_size": params.page_size,
  }


@router.get("/my")
async def get_my_products(
  current_seller: CurrentSellerDep,
  db: AsyncSessionDep
) -> list[ProductResponse]:
  """
  Возвращает список всех товаров текущего пользователя (включая неактивные).
  """
  return (
    await db.scalars(
      select(Product)
      .where(Product.seller_id == current_seller.id)
    )
  ).all()


@router.post("", status_code=status.HTTP_201_CREATED)
async def create_product(
  product_create: ProductCreate,
  db: AsyncSessionDep,
  current_seller: CurrentSellerDep
) -> ProductResponse:
  """
  Создаёт новый товар, привязанный к текущему пользователю.
  """
  category_db = await db.scalar(
    select(Category).where(
      Category.id == product_create.category_id,
      Category.is_active == True
    )
  )
  if category_db is None:
    raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Category not found or inactive")

  new_product_db = Product(**product_create.model_dump(), seller_id=current_seller.id)
  db.add(new_product_db)
  await db.commit()
  return new_product_db
# Для 37-38 стр. кода:
# Механизм кэширования (use_cache=True)
# Когда FastAPI видит, что несколько зависимостей в одном запросе ссылаются на один и тот же get_async_db, он делает следующее:
# Вызывает get_async_db в первый раз, получает сессию и сохраняет её в «словарь-кэш» текущего запроса.
# Когда следующая функция (например, наш эндпоинт) просит ту же зависимость, FastAPI просто берет её из этого кэша и отдает ту же самую сессию.
# По умолчанию параметр use_cache в Depends всегда равен True


@router.get("/category/{category_id}")
async def get_products_by_category(
  category_id: int,
  db: AsyncSessionDep
) -> list[ProductResponse]:
  """
  Возвращает список товаров в указанной категории по её ID.
  """
  category_db = await db.scalar(
    select(Category).where(
      Category.id == category_id,
      Category.is_active == True
    )
  )
  if category_db is None:
    raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Category not found or inactive")

  products_db = (
    await db.scalars(
      select(Product).where(
        Product.category_id == category_id,
        Product.is_active == True
      )
    )
  ).all()
  return products_db


@router.get("/{product_id}")
async def get_product(
  product_id: int,
  db: AsyncSessionDep
) -> ProductResponse:
  """
  Возвращает детальную информацию о товаре по его ID.
  """
  product_db = await db.scalar(
    select(Product).where(
      Product.id == product_id,
      Product.is_active == True
    )
  )
  if product_db is None:
    raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Product not found or inactive")

  category_db = await db.scalar(
    select(Category).where(
      Category.id == product_db.category_id,
      Category.is_active == True
    )
  )
  if category_db is None:
    raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Category not found or inactive")

  return product_db


@router.put("/{product_id}")
async def update_product(
  product_id: int,
  product_full_update: ProductFullUpdate,
  db: AsyncSessionDep,
  current_seller: CurrentSellerDep
) -> ProductResponse:
  """
  Обновляет товар по его ID, если он принадлежит текущему пользователю.
  """
  product_db = await db.scalar(
    select(Product).where(
      Product.id == product_id,
      Product.is_active == True
    )
  )
  if product_db is None:
    raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Product not found")
  if product_db.seller_id != current_seller.id:
    raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="You can only update your own products")

  category_db = await db.scalar(
    select(Category).where(
      Category.id == product_full_update.category_id,
      Category.is_active == True
    )
  )
  if category_db is None:
    raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Category not found or inactive")

  await db.execute(
    update(Product).where(
      Product.id == product_id
    ).values(**product_full_update.model_dump())
  )
  await db.commit()
  await db.refresh(product_db)
  return product_db


@router.delete("/{product_id}")
async def delete_product(product_id: int, db: AsyncSessionDep, current_seller: CurrentSellerDep) -> dict:
  """
  Удаляет товар по его ID, если он принадлежит текущему пользователю.
  """
  product_db = await db.scalar(
    select(Product).where(
      Product.id == product_id,
      Product.is_active == True
    )
  )
  if product_db is None:
    raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Product not found or inactive")
  if product_db.seller_id != current_seller.id:
    raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="You can only delete your own products")

  product_db.is_active = False # Можно так: db.execute(update(Product).where(Product.id == product_id).values(is_active=False))
  await db.commit()
  return {"status": "success", "message": "Product marked as inactive"}
