from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.domain.entities import AuditEvent
from app.domain.enums import Action, ObjectType, Outcome, Role
from app.infra.db.models import AuditEventRow


def to_domain(row: AuditEventRow) -> AuditEvent:
    return AuditEvent(
        id=row.id,
        at=row.at,
        actor_id=row.actor_id,
        actor_role=row.actor_role,
        action=row.action,
        object_type=row.object_type,
        object_id=row.object_id,
        outcome=row.outcome,
        reason=row.reason,
        client_ip=row.client_ip,
    )


class AuditRepository:
    """Только чтение и добавление. Методов изменения здесь нет намеренно —
    их не было бы смысла писать: роль БД такие запросы отклонит."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def add(
        self,
        actor_id: UUID | None,
        actor_role: Role | None,
        action: Action,
        object_type: ObjectType,
        object_id: UUID | None,
        outcome: Outcome,
        reason: str | None,
        client_ip: str | None,
    ) -> None:
        self._session.add(
            AuditEventRow(
                actor_id=actor_id,
                actor_role=actor_role,
                action=action,
                object_type=object_type,
                object_id=object_id,
                outcome=outcome,
                reason=reason,
                client_ip=client_ip,
            )
        )

    async def list_recent(
        self,
        limit: int = 100,
        actor_id: UUID | None = None,
        object_id: UUID | None = None,
        outcome: Outcome | None = None,
    ) -> list[AuditEvent]:
        query = select(AuditEventRow).order_by(AuditEventRow.at.desc()).limit(limit)
        if actor_id is not None:
            query = query.where(AuditEventRow.actor_id == actor_id)
        if object_id is not None:
            query = query.where(AuditEventRow.object_id == object_id)
        if outcome is not None:
            query = query.where(AuditEventRow.outcome == outcome)

        rows = await self._session.scalars(query)
        return [to_domain(row) for row in rows]
