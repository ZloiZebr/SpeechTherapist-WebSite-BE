import asyncio

from sqlalchemy import select

from app.apps.users.auth import hash_password
from app.apps.users.models import User
from app.core.db.session import AsyncSessionLocal
import getpass
from app.apps.users.models import User, RefreshSession
from app.apps.services.models import BaseService, UserService
from app.apps.booking.models import Booking
from app.apps.working_days.models import WorkingDay


async def create_admin() -> None:
    email = input("Email: ")
    password = getpass.getpass("Пароль: ")
    name = input("Имя: ")
    surname = input("Фамилия: ")

    if not password:
        print("Пароль не может быть пустым")
        return

    if len(password) < 8:
        print("Пароль должен содержать минимум 8 символов")
        return

    async with AsyncSessionLocal() as db:
        existing = await db.scalar(select(User).where(User.email == email))
        if existing is not None:
            print("Пользователь с таким email уже существует")
            return

        db.add(User(
            email=email,
            hashed_password=hash_password(password),
            name=name,
            surname=surname,
            role="admin",
        ))
        await db.commit()
        print(f"Администратор {email} создан")


if __name__ == "__main__":
    asyncio.run(create_admin())