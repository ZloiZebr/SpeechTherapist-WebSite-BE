from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    # Настройка для поиска .env файла
    model_config = SettingsConfigDict(env_file=".env")

    # Данные из .env
    DB_USER: str
    DB_PASS: str
    DB_HOST: str
    DB_PORT: int
    DB_NAME: str
    

    @property
    def DATABASE_URL(self) -> str:
      # Собираем строку прямо здесь, чтобы не дублировать логику
      return f"postgresql+asyncpg://{self.DB_USER}:{self.DB_PASS}@{self.DB_HOST}:{self.DB_PORT}/{self.DB_NAME}"

    SECRET_KEY: str
    ALGORITHM: str
    ACCESS_TOKEN_EXPIRE_MINUTES: int
    REFRESH_TOKEN_EXPIRE_DAYS: int

    PROJECT_TIMEZONE: str
    SLOT_STEP_MINUTES: int 

    SMTP_HOST: str
    SMTP_PORT: int
    SMTP_USER: str      
    SMTP_PASSWORD: str
    EMAIL_FROM: str
    
settings = Settings()
