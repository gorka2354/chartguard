"""Единая точка «проверить право и записать результат в журнал».

Раньше эта пара жила в приватных `_require` каждого сервиса, а действия,
не привязанные к пациенту (чтение журнала, сброс данных), проверялись
через `decide()` напрямую — и в журнал не попадали. В результате самые
чувствительные обращения, включая попытку постороннего заглянуть в аудит,
не оставляли следа.

Теперь любой сервис проходит через `AccessGuard.require`. Решение и его
запись в журнал неразделимы: и разрешение, и отказ фиксируются всегда.
"""

from uuid import UUID

from app.domain.entities import Patient, User
from app.domain.enums import Action, Outcome
from app.services.audit import AuditLogger, object_type_for
from app.services.exceptions import AccessDenied
from app.services.policies import decide


class AccessGuard:
    def __init__(self, audit: AuditLogger) -> None:
        self._audit = audit

    async def require(
        self,
        user: User,
        action: Action,
        *,
        patient: Patient | None = None,
        object_id: UUID | None = None,
    ) -> None:
        """Проверяет право, пишет исход в журнал и бросает при отказе.

        `object_id` указывается, когда объект действия — не сам пациент
        (запись в карте, вложение): расследовать инцидент нужно по тому,
        к чему обращались. Если не задан, в журнал идёт идентификатор
        пациента, а для действий без объекта — ничего.
        """
        decision = decide(user, action, patient)
        await self._audit.record(
            actor=user,
            action=action,
            object_type=object_type_for(action),
            object_id=object_id if object_id is not None else (patient.id if patient else None),
            outcome=Outcome.ALLOWED if decision.allowed else Outcome.DENIED,
            reason=decision.reason,
        )
        if not decision.allowed:
            raise AccessDenied(decision.reason or "доступ запрещён")
