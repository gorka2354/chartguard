from datetime import date, datetime
from uuid import UUID

from pydantic import BaseModel, Field

from app.domain.enums import Action, ObjectType, Outcome, Role


class LoginRequest(BaseModel):
    email: str
    password: str


class DemoLoginRequest(BaseModel):
    """Вход в один клик — только для стенда."""

    role: Role


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"


class UserResponse(BaseModel):
    id: UUID
    full_name: str
    email: str
    role: Role


class PatientResponse(BaseModel):
    id: UUID
    full_name: str
    birth_date: date
    phone: str
    insurance_policy: str
    attending_doctor_id: UUID
    masked_fields: list[str] = Field(
        default_factory=list,
        description="Поля, скрытые для текущей роли. Значения заменены на сервере.",
    )


class ChartResponse(BaseModel):
    id: UUID
    patient_id: UUID
    author_id: UUID
    title: str
    body: str
    created_at: datetime


class ChartCreateRequest(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    body: str = Field(min_length=1)


class AttachmentResponse(BaseModel):
    id: UUID
    chart_id: UUID
    uploaded_by: UUID
    filename: str
    content_type: str
    size_bytes: int
    created_at: datetime


class DownloadLinkResponse(BaseModel):
    url: str = Field(description="Подписанная ссылка с ограниченным сроком жизни")
    expires_in_seconds: int
    direct_url: str = Field(
        description="Прямой адрес объекта в хранилище. Должен отвечать отказом — "
        "показывается на стенде, чтобы это можно было проверить."
    )


class AuditEventResponse(BaseModel):
    id: UUID
    at: datetime
    actor_id: UUID | None
    actor_role: Role | None
    action: Action
    object_type: ObjectType
    object_id: UUID | None
    outcome: Outcome
    reason: str | None
    client_ip: str | None


class AccessDeniedResponse(BaseModel):
    """Тело ответа 403. Причина показывается пользователю и пишется в журнал."""

    detail: str = "доступ запрещён"
    reason: str
