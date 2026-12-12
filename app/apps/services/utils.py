from app.core.db.dependencies import AsyncSessionDep  # тип — только для аннотации
from app.apps.services.models import BaseService, UserService


async def create_user_service(
  db: AsyncSessionDep,
  base_service: BaseService,
  user_id: int,
) -> UserService:
  """Создаёт услугу пользователю с фиксацией цены и количества занятий."""
  new_user_service = UserService(
    service_id=base_service.id,
    user_id=user_id,
    fixed_price=base_service.price,
    total_quantity=base_service.quantity,
    remaining_quantity=base_service.quantity,
  )
  db.add(new_user_service)
  await db.commit()
  await db.refresh(new_user_service)
  return new_user_service