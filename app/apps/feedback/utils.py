from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.apps.feedback.models import FeedbackQuestion


async def get_feedback_or_404(feedback_id: int, db: AsyncSession) -> FeedbackQuestion:
  feedback = await db.get(FeedbackQuestion, feedback_id)
  if feedback is None:
    raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Вопрос не найден")
  return feedback
