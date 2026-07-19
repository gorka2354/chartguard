"""Запись в журнал и его чтение.

Событие пишется в собственной транзакции, отдельной от транзакции запроса.
Причина в том, что отказ по правам — это исключение, а исключение
откатывает транзакцию запроса целиком. Пиши мы журнал в общей транзакции,
из него исчезали бы ровно отказы, то есть самая ценная его часть.

Журнал фиксирует решение о доступе, а не факт изменения данных: событие
«разрешено» означает, что проверка прав пройдена. Это осознанная граница
ответственности, и она делает запись независимой от исхода транзакции.
"""

from typing import TYPE_CHECKING
from uuid import UUID

from app.domain.entities import AuditEvent, User
from app.domain.enums import Action, ObjectType, Outcome
from app.infra.db.session import session_factory
from app.infra.request_context import get_client_ip
from app.repositories.audit import AuditRepository

if TYPE_CHECKING:
    # Только для аннотации: AccessGuard импортирует этот модуль,
    # поэтому обратная ссылка держится вне рантайма, чтобы не было цикла.
    from app.services.access import AccessGuard


class AuditLogger:
    async def record(
        self,
        actor: User | None,
        action: Action,
        object_type: ObjectType,
        object_id: UUID | None,
        outcome: Outcome,
        reason: str | None = None,
    ) -> None:
        async with session_factory() as session:
            await AuditRepository(session).add(
                actor_id=actor.id if actor else None,
                actor_role=actor.role if actor else None,
                action=action,
                object_type=object_type,
                object_id=object_id,
                outcome=outcome,
                reason=reason,
                client_ip=get_client_ip(),
            )
            await session.commit()


class AuditService:
    """Чтение журнала. Доступно только администратору.

    Само обращение к журналу тоже проходит через `AccessGuard` и поэтому
    попадает в журнал — включая попытку постороннего заглянуть в него,
    ровно тот отказ, ради которого журнал и ведётся.
    """

    def __init__(self, repository: AuditRepository, guard: "AccessGuard") -> None:
        self._repository = repository
        self._guard = guard

    async def list_recent(
        self,
        user: User,
        limit: int = 100,
        actor_id: UUID | None = None,
        object_id: UUID | None = None,
        outcome: Outcome | None = None,
    ) -> list[AuditEvent]:
        await self._guard.require(user, Action.AUDIT_READ)
        return await self._repository.list_recent(
            limit=limit, actor_id=actor_id, object_id=object_id, outcome=outcome
        )


def object_type_for(action: Action) -> ObjectType:
    """К какому типу объекта относится действие."""
    match action:
        case Action.PATIENT_LIST | Action.PATIENT_READ:
            return ObjectType.PATIENT
        case Action.CHART_READ | Action.CHART_CREATE:
            return ObjectType.CHART
        case Action.ATTACHMENT_UPLOAD | Action.ATTACHMENT_DOWNLOAD:
            return ObjectType.ATTACHMENT
        case Action.AUDIT_READ:
            return ObjectType.AUDIT
        case Action.USER_MANAGE:
            return ObjectType.USER
