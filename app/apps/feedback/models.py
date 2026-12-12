from datetime import datetime

from sqlalchemy import DateTime, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db.base import int_pk
from app.core.db.session import Base


class FeedbackQuestion(Base):
  __tablename__ = "feedback_questions"

  id: Mapped[int] = mapped_column(primary_key=True)
  name: Mapped[str] = mapped_column(String(100))
  email: Mapped[str] = mapped_column(String(254))  # максимальная длина email по стандарту
  phone: Mapped[str | None] = mapped_column(String(20))
  question: Mapped[str] = mapped_column(Text)
  answer: Mapped[str | None] = mapped_column(Text)
  is_answered: Mapped[bool] = mapped_column(default=False)
  answered_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
  created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

  def __repr__(self) -> str:
    return f"FeedbackQuestion(id={self.id!r}, email={self.email!r}, is_answered={self.is_answered!r})"
