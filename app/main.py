from fastapi import FastAPI
from pathlib import Path
from fastapi.staticfiles import StaticFiles
from app.apps.media.router import router as media_router
from app.apps.feedback.router import router as feedback_router
from app.apps.reviews.router import router as reviews_router
from app.apps.comments.router import router as comments_router
from app.apps.articles.router import router as articles_router
from app.apps.working_days.router import router as working_days_router
from app.apps.booking.router import router as booking_router
from app.apps.services.router import router as services_router
from app.apps.users.router import router as users_router
from app.apps.stats.router import router as stats_router
from fastapi.middleware.cors import CORSMiddleware


# Создаём приложение FastAPI
app = FastAPI(
  title="SpeechTherapist Darya Nikittseva Site",
  version="0.0.1",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

UPLOAD_DIR = Path("uploads")
UPLOAD_DIR.mkdir(exist_ok=True)
app.mount("/uploads", StaticFiles(directory=UPLOAD_DIR), name="uploads")

# Подключаем маршруты 
app.include_router(media_router)
app.include_router(feedback_router)
app.include_router(reviews_router)
app.include_router(comments_router)
app.include_router(articles_router)
app.include_router(working_days_router)
app.include_router(booking_router)
app.include_router(services_router)
app.include_router(users_router)
app.include_router(stats_router)  


# Корневой эндпоинт для проверки
@app.get("/")
async def root():
  """
  Корневой маршрут, подтверждающий, что API работает.
  """
  return {"message": "Добро пожаловать в API сайта логопеда Дарьи Никитцевой!"}
