"""Отображение домена на таблицы.

ORM-модели живут только здесь. Слои выше работают с доменными сущностями
из app/domain/entities.py — репозитории отвечают за преобразование.
"""

from datetime import date, datetime
from enum import StrEnum
from uuid import UUID, uuid4

from sqlalchemy import (
    BigInteger,
    Date,
    DateTime,
    ForeignKey,
    String,
    Text,
    func,
)
from sqlalchemy.dialects.postgresql import ENUM as PgEnum
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

from app.domain.enums import Action, ObjectType, Outcome, Role


class Base(DeclarativeBase):
    pass


def _values(enum_cls: type[StrEnum]) -> list[str]:
    """Хранить в БД значения enum, а не имена членов."""
    return [member.value for member in enum_cls]


role_enum = PgEnum(Role, name="role", values_callable=_values)
action_enum = PgEnum(Action, name="action", values_callable=_values)
outcome_enum = PgEnum(Outcome, name="outcome", values_callable=_values)
object_type_enum = PgEnum(ObjectType, name="object_type", values_callable=_values)


class UserRow(Base):
    __tablename__ = "users"

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    full_name: Mapped[str] = mapped_column(String(200))
    email: Mapped[str] = mapped_column(String(320), unique=True, index=True)
    password_hash: Mapped[str] = mapped_column(String(200))
    role: Mapped[Role] = mapped_column(role_enum)


class PatientRow(Base):
    __tablename__ = "patients"

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    full_name: Mapped[str] = mapped_column(String(200))
    birth_date: Mapped[date] = mapped_column(Date())
    # Поля, которые маскируются для медсестры — маскирование делает сервисный слой,
    # в базе они хранятся как есть.
    phone: Mapped[str] = mapped_column(String(32))
    insurance_policy: Mapped[str] = mapped_column(String(32))
    attending_doctor_id: Mapped[UUID] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"))
    # Учётка пациента, если заведена. Оба FK смотрят из patients в users —
    # направление выбрано так, чтобы не возникало цикла внешних ключей.
    user_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True, unique=True
    )


class ChartRow(Base):
    __tablename__ = "charts"

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    patient_id: Mapped[UUID] = mapped_column(
        ForeignKey("patients.id", ondelete="CASCADE"), index=True
    )
    author_id: Mapped[UUID] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"))
    title: Mapped[str] = mapped_column(String(200))
    body: Mapped[str] = mapped_column(Text())
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class AttachmentRow(Base):
    __tablename__ = "attachments"

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    chart_id: Mapped[UUID] = mapped_column(ForeignKey("charts.id", ondelete="CASCADE"), index=True)
    uploaded_by: Mapped[UUID] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"))
    filename: Mapped[str] = mapped_column(String(255))
    content_type: Mapped[str] = mapped_column(String(127))
    size_bytes: Mapped[int] = mapped_column(BigInteger())
    storage_key: Mapped[str] = mapped_column(String(512), unique=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class AuditEventRow(Base):
    """Журнал. Только INSERT и SELECT.

    Запрет на изменение задаётся правами роли БД в миграции inc-4,
    а не соглашением в коде: даже администратор приложения не может
    отредактировать или удалить запись.
    """

    __tablename__ = "audit_events"

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), index=True
    )
    actor_id: Mapped[UUID | None] = mapped_column(nullable=True, index=True)
    actor_role: Mapped[Role | None] = mapped_column(role_enum, nullable=True)
    action: Mapped[Action] = mapped_column(action_enum, index=True)
    object_type: Mapped[ObjectType] = mapped_column(object_type_enum)
    object_id: Mapped[UUID | None] = mapped_column(nullable=True, index=True)
    outcome: Mapped[Outcome] = mapped_column(outcome_enum, index=True)
    reason: Mapped[str | None] = mapped_column(String(500), nullable=True)
    client_ip: Mapped[str | None] = mapped_column(String(45), nullable=True)
