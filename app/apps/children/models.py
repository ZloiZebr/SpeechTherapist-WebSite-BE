from datetime import datetime

from sqlalchemy import DateTime, String, Numeric, ForeignKey, func
from sqlalchemy.orm import Mapped, mapped_column, relationship
from decimal import Decimal

from app.core.db.base import int_pk
from app.core.db.session import Base

from typing import TYPE_CHECKING
if TYPE_CHECKING:
  from apps.categories.models import Category
  from apps.users.models import User


class Product(Base):
  __tablename__ = "products"

  id: Mapped[int_pk]
  name: Mapped[str] = mapped_column(String(100)) # Здесь у нас: nullable=False
  description: Mapped[str | None] = mapped_column(String(500)) # Здесь у нас: nullable=True
  price: Mapped[Decimal] = mapped_column(Numeric(10, 2)) # Здесь у нас: nullable=False
  image_url: Mapped[str | None] = mapped_column(String(200)) # Здесь у нас: nullable=True
  stock: Mapped[int] # Здесь у нас: mapped_column(Integer, nullable=False)
  is_active: Mapped[bool] = mapped_column(default=True) # Здесь у нас: Boolean, nullable=False
  category_id: Mapped[int] = mapped_column(ForeignKey("categories.id")) # Здесь у нас: nullable=False
  seller_id: Mapped[int] = mapped_column(ForeignKey("users.id")) # Здесь у нас: nullable=False
  created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now()) # Здесь у нас: nullable=False
  updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now()) # Здесь у нас: nullable=False

  category: Mapped["Category"] = relationship(back_populates="products") # Здесь у нас: "Category"
  seller: Mapped["User"] = relationship(back_populates="products") # Здесь у нас: "User"
  # параметры которые я указал в комментариях можно указать явно
