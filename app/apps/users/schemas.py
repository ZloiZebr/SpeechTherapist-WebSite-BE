from pydantic import BaseModel, Field, ConfigDict, EmailStr, SecretStr
from typing import Annotated


class UserCreate(BaseModel):
  email: Annotated[EmailStr, Field(description="Email пользователя")]
  name: Annotated[str, Field(description="Имя пользователя")]
  surname: Annotated[str, Field(description="Фамилия пользователя")]
  password: Annotated[SecretStr, Field(min_length=8, description="Пароль (минимум 8 символов)")] # SecretStr - для защиты пароля от случайного логирования
  role: Annotated[str, Field(pattern="^(client|admin)$", description="Роль: 'client' или 'admin'")] = "client"


class UserResponse(BaseModel):
  id: int
  email: EmailStr
  name: str
  surname: str
  is_active: bool
  role: str

  model_config = ConfigDict(from_attributes=True)
