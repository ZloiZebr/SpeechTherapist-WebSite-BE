from pydantic import BaseModel, Field, ConfigDict, EmailStr, SecretStr
from typing import Annotated


class UserCreate(BaseModel):
  email: Annotated[EmailStr, Field(description="Email пользователя")]
  password: Annotated[SecretStr, Field(min_length=8, description="Пароль (минимум 8 символов)")] # SecretStr - для защиты пароля от случайного логирования
  role: Annotated[str, Field(pattern="^(buyer|seller|admin)$", description="Роль: 'buyer' или 'seller'")] = "buyer"


class UserResponse(BaseModel):
  id: int
  email: EmailStr
  is_active: bool
  role: str

  model_config = ConfigDict(from_attributes=True)
