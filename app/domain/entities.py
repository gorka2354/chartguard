"""Доменные сущности.

Намеренно без SQLAlchemy и без Pydantic: домен не знает ни про базу, ни про HTTP.
Отображение на таблицы живёт в app/infra/db, схемы ответов — в app/api.
"""

from dataclasses import dataclass
from datetime import date, datetime
from uuid import UUID

from app.domain.enums import Action, ObjectType, Outcome, Role


@dataclass(frozen=True, slots=True)
class User:
    id: UUID
    full_name: str
    email: str
    role: Role

    @property
    def is_staff(self) -> bool:
        return self.role in (Role.ADMIN, Role.DOCTOR, Role.NURSE)


@dataclass(frozen=True, slots=True)
class Patient:
    id: UUID
    full_name: str
    birth_date: date
    phone: str
    insurance_policy: str
    attending_doctor_id: UUID
    # Учётка пациента, если она заведена. Ссылка идёт отсюда в users, а не наоборот:
    # пациент существует как сущность предметной области независимо от того,
    # есть ли у него доступ в систему. Обратное направление давало бы цикл FK.
    user_id: UUID | None = None


@dataclass(frozen=True, slots=True)
class Chart:
    """Запись в карте пациента."""

    id: UUID
    patient_id: UUID
    author_id: UUID
    title: str
    body: str
    created_at: datetime


@dataclass(frozen=True, slots=True)
class Attachment:
    id: UUID
    chart_id: UUID
    uploaded_by: UUID
    filename: str
    content_type: str
    size_bytes: int
    # Ключ объекта в хранилище. Наружу не отдаётся никогда:
    # клиент получает только временную подписанную ссылку.
    storage_key: str
    created_at: datetime


@dataclass(frozen=True, slots=True)
class AuditEvent:
    """Запись журнала. Создаётся и читается, но никогда не изменяется.

    Неизменяемость обеспечивается не на уровне кода, а правами роли БД:
    у сервисного пользователя нет UPDATE и DELETE на эту таблицу (см. inc-4).
    """

    id: UUID
    at: datetime
    actor_id: UUID | None
    actor_role: Role | None
    action: Action
    object_type: ObjectType
    object_id: UUID | None
    outcome: Outcome
    # Причина отказа — человекочитаемая, показывается в журнале.
    reason: str | None
    client_ip: str | None
