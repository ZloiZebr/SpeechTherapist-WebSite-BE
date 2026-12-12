from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, BackgroundTasks, Query, status
from sqlalchemy import select

from app.apps.feedback.email import send_answer_email
from app.apps.feedback.models import FeedbackQuestion
from app.apps.feedback.schemas import FeedbackAnswerUpdate, FeedbackCreate, FeedbackResponse
from app.apps.feedback.utils import get_feedback_or_404
from app.apps.users.dependencies import CurrentAdminDep
from app.core.db.dependencies import AsyncSessionDep

router = APIRouter(prefix="/feedback", tags=["feedback"])


# Задать вопрос (публичный, без регистрации)
@router.post("", status_code=status.HTTP_201_CREATED)
async def create_feedback(
  feedback_create: FeedbackCreate,
  db: AsyncSessionDep,
) -> FeedbackResponse:
  db_new_feedback = FeedbackQuestion(
    name=feedback_create.name,
    email=feedback_create.email,
    phone=feedback_create.phone,
    question=feedback_create.question,
  )
  db.add(db_new_feedback)
  await db.commit()
  await db.refresh(db_new_feedback)
  return db_new_feedback


# Список вопросов (только админ), фильтр по статусу ответа
@router.get("")
async def get_feedback_list(
  db: AsyncSessionDep,
  _: CurrentAdminDep,
  is_answered: Annotated[bool | None, Query(description="Фильтр: true — отвеченные, false — неотвеченные, не указан — все")] = None,
) -> list[FeedbackResponse]:
  stmt = select(FeedbackQuestion).order_by(FeedbackQuestion.created_at.desc())
  if is_answered is not None:
    stmt = stmt.where(FeedbackQuestion.is_answered == is_answered)
  rows = await db.scalars(stmt)
  return list(rows)


# Ответить на вопрос (только админ)
@router.patch("/{feedback_id}")
async def answer_feedback(
  feedback_id: int,
  feedback_update: FeedbackAnswerUpdate,
  background_tasks: BackgroundTasks,
  db: AsyncSessionDep,
  _: CurrentAdminDep,
) -> FeedbackResponse:
  feedback = await get_feedback_or_404(feedback_id, db)

  is_first_answer = not feedback.is_answered
  feedback.answer = feedback_update.answer
  feedback.is_answered = True
  feedback.answered_at = datetime.now(UTC)
  await db.commit()
  await db.refresh(feedback)

  if is_first_answer or feedback_update.resend:
    background_tasks.add_task(
      send_answer_email,
      to_email=feedback.email,
      name=feedback.name,
      question=feedback.question,
      answer=feedback.answer,
    )
  return feedback


# Удалить вопрос (только админ)
@router.delete("/{feedback_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_feedback(
  feedback_id: int,
  db: AsyncSessionDep,
  _: CurrentAdminDep,
) -> None:
  feedback = await get_feedback_or_404(feedback_id, db)
  await db.delete(feedback)
  await db.commit()
