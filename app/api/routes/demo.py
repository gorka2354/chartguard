from fastapi import APIRouter, status

from app.api.deps import AccessGuardDep, CurrentUser
from app.domain.enums import Action
from scripts.seed import seed

router = APIRouter(prefix="/demo", tags=["demo"])


@router.post("/reset", status_code=status.HTTP_204_NO_CONTENT)
async def reset_demo_data(user: CurrentUser, guard: AccessGuardDep) -> None:
    """Возвращает демо-данные в исходное состояние.

    Существует только потому, что это демонстрация: посетитель должен
    иметь возможность всё сломать и вернуть как было. Проверка права идёт
    через тот же guard, что и остальные действия, поэтому сам сброс —
    и разрешённый, и отклонённый — попадает в журнал.

    Журнал аудита сброс не трогает (см. scripts/seed.py): он переживает
    сброс, иначе обещание неизменяемости было бы ложным.

    В рабочей системе такого эндпоинта не существует.
    """
    await guard.require(user, Action.USER_MANAGE)
    await seed()
