from datetime import date

from pydantic import BaseModel, Field, ConfigDict, EmailStr, SecretStr
from typing import Annotated, Literal


class UserCreate(BaseModel):
  email: Annotated[EmailStr, Field(description="Email пользователя")]
  name: Annotated[str, Field(description="Имя пользователя")]
  surname: Annotated[str, Field(description="Фамилия пользователя")]
  password: Annotated[SecretStr, Field(min_length=8, description="Пароль (минимум 8 символов)")] # SecretStr - для защиты пароля от случайного логирования
  


class UserResponse(BaseModel):
  id: int
  email: EmailStr
  name: str
  surname: str
  is_active: bool
  role: str

  model_config = ConfigDict(from_attributes=True)

class AdminRoleUpdate(BaseModel):
  """Модель для назначения роли пользователю администратором."""
  role: Annotated[Literal["client", "admin"], Field(description="Новая роль пользователя")]

class UserProfileUpdate(BaseModel):
  """
  Доступные для самостоятельного изменения поля профиля.
  Email и роль менять нельзя — их нет в схеме.
  """
  name: Annotated[str, Field(min_length=1, max_length=100)] | None = None
  surname: Annotated[str, Field(min_length=1, max_length=100)] | None = None


class PasswordChange(BaseModel):
  old_password: SecretStr
  new_password: Annotated[SecretStr, Field(min_length=8)]

class ChildCreate(BaseModel):
    name: Annotated[str, Field(min_length=1, max_length=100)]
    surname: Annotated[str, Field(min_length=1, max_length=100)]
    birth_date: Annotated[date, Field(description="Дата рождения ребёнка")]


class ChildUpdate(BaseModel):
    """Опциональные поля — меняется только то, что передано."""
    name: Annotated[str, Field(min_length=1, max_length=100)] | None = None
    surname: Annotated[str, Field(min_length=1, max_length=100)] | None = None
    birth_date: date | None = None


class ChildResponse(BaseModel):
    """
    Данные ребёнка пользователя.
    """
    id: Annotated[int, Field(description="Идентификатор ребёнка")]
    parent_id: Annotated[int, Field(description="ID родителя (пользователя)")]
    surname: Annotated[str, Field(description="Фамилия")]
    name: Annotated[str, Field(description="Имя")]
    birth_date: Annotated[date, Field(description="Дата рождения")]

    model_config = ConfigDict(from_attributes=True)

class ChildAdminResponse(BaseModel):
    id: int
    name: str
    surname: str
    birth_date: date
    age: int  # подтянется из hybrid_property

    model_config = ConfigDict(from_attributes=True)


class UserAdminResponse(UserResponse):
    children: list[ChildAdminResponse] = []

    model_config = ConfigDict(from_attributes=True)


class AdminUserStatusUpdate(BaseModel):
    is_active: Annotated[bool, Field(description="Новое состояние: активен или заблокирован")]