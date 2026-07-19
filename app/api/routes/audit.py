from typing import Annotated, Any
from uuid import UUID

from fastapi import APIRouter, Query, status

from app.api.deps import AuditServiceDep, CurrentUser
from app.api.schemas import AccessDeniedResponse, AuditEventResponse
from app.domain.enums import Outcome

router = APIRouter(prefix="/audit", tags=["audit"])

DENIED: dict[int | str, dict[str, Any]] = {
    status.HTTP_403_FORBIDDEN: {"model": AccessDeniedResponse}
}


@router.get(
    "",
    response_model=list[AuditEventResponse],
    responses=DENIED,
    summary="Журнал действий (только администратор)",
)
async def list_audit(
    user: CurrentUser,
    service: AuditServiceDep,
    limit: Annotated[int, Query(ge=1, le=500)] = 100,
    actor_id: UUID | None = None,
    object_id: UUID | None = None,
    outcome: Outcome | None = None,
) -> list[AuditEventResponse]:
    events = await service.list_recent(
        user, limit=limit, actor_id=actor_id, object_id=object_id, outcome=outcome
    )
    return [AuditEventResponse.model_validate(event, from_attributes=True) for event in events]
