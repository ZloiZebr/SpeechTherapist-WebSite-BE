from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker, DeclarativeBase


# Строка подключения для SQLite
DATABASE_URL = "sqlite:///cryshopa.db"

# Создаём Engine
engine = create_engine(DATABASE_URL, echo=True) # echo=True - включить логирование всех SQL-запросов прямо в консоль нашего приложения

# Настраиваем фабрику сессий
SessionLocal = sessionmaker(bind=engine) # Создаём фабрику, а не сессию


# Определяем базовый класс для моделей
class Base(DeclarativeBase):
  pass



# --------------- Асинхронное подключение к PostgreSQL -------------------------
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker

from app.core.config import settings # Импортируем готовый объект настроек

# Создаём Engine
async_engine = create_async_engine(settings.DATABASE_URL, echo=True) # echo=True - включить логирование всех SQL-запросов прямо в консоль нашего приложения

# Настраиваем фабрику сессий
AsyncSessionLocal = async_sessionmaker(bind=async_engine, expire_on_commit=False) # Создаём фабрику, а не сессию # expire_on_commit=False - в асинхронном коде это обязательно, без этого после commit() объекты «протухнут», и любая попытка обратиться к ним вызовет ошибку, так как асинхронная сессия не может сама сделать скрытый дозапрос (Lazy Load).
