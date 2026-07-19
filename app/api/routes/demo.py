from fastapi import APIRouter, status

from app.api.deps import CurrentUser
from app.domain.enums import Action
from app.services.exceptions import AccessDenied
from app.services.policies import decide
from scripts.seed import seed

router = APIRouter(prefix="/demo", tags=["demo"])


@router.post("/reset", status_code=status.HTTP_204_NO_CONTENT)
async def reset_demo_data(user: CurrentUser) -> None:
    """Возвращает стенд в исходное состояние.

    Существует только потому, что это демонстрация: посетитель должен
    иметь возможность всё сломать и вернуть как было. Сид работает под
    владельцем схемы — у роли приложения нет права удалять записи журнала,
    и это правильно: сброс демо-данных административная операция.

    В рабочей системе такого эндпоинта не существует.
    """
    decision = decide(user, Action.USER_MANAGE)
    if not decision.allowed:
        raise AccessDenied(decision.reason or "сброс доступен только администратору")
    await seed()
