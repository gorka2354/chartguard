"""Единственное место, где принимается решение о доступе.

Ни один слой выше не проверяет права самостоятельно: HTTP-обработчики
спрашивают `decide(...)` и подчиняются ответу. Благодаря этому всю модель
доступа видно на одном экране, а не по крупицам в двадцати обработчиках.

Три типа ограничений, каждый демонстрирует своя роль:

* по объекту   — врач видит только своих пациентов, пациент только себя;
* по операции  — медсестра не может ничего изменить;
* по полю      — медсестре не отдаются телефон и номер полиса.

Доступ к записи в карте и к вложению всегда сводится к доступу к пациенту:
если человек не имеет права видеть пациента, он не имеет права видеть
ни его карту, ни его файлы. Поэтому объектная проверка принимает пациента.
"""

from dataclasses import dataclass

from app.domain.entities import Patient, User
from app.domain.enums import Action, Role

# Что роль может делать в принципе, до проверки конкретного объекта.
CAPABILITIES: dict[Role, frozenset[Action]] = {
    Role.ADMIN: frozenset(Action),
    Role.DOCTOR: frozenset(
        {
            Action.PATIENT_LIST,
            Action.PATIENT_READ,
            Action.CHART_READ,
            Action.CHART_CREATE,
            Action.ATTACHMENT_UPLOAD,
            Action.ATTACHMENT_DOWNLOAD,
        }
    ),
    # Медсестра: тот же обзор, что у врача, но ни одного изменяющего действия.
    Role.NURSE: frozenset(
        {
            Action.PATIENT_LIST,
            Action.PATIENT_READ,
            Action.CHART_READ,
            Action.ATTACHMENT_DOWNLOAD,
        }
    ),
    # Пациент не получает списка пациентов вообще — только собственную карту.
    Role.PATIENT: frozenset(
        {
            Action.PATIENT_READ,
            Action.CHART_READ,
            Action.ATTACHMENT_DOWNLOAD,
        }
    ),
}

# Поля пациента, которые видны не всем.
SENSITIVE_PATIENT_FIELDS = ("phone", "insurance_policy")
MASK = "•••"


@dataclass(frozen=True, slots=True)
class Decision:
    allowed: bool
    # Причина отказа — человекочитаемая: попадает и в ответ, и в журнал.
    reason: str | None = None

    @staticmethod
    def allow() -> "Decision":
        return Decision(allowed=True)

    @staticmethod
    def deny(reason: str) -> "Decision":
        return Decision(allowed=False, reason=reason)


def decide(user: User, action: Action, patient: Patient | None = None) -> Decision:
    """Единая точка принятия решения о доступе.

    `patient` передаётся для действий над конкретным объектом. Для действий
    без объекта (список, журнал, управление пользователями) он не нужен.
    """
    if action not in CAPABILITIES[user.role]:
        return Decision.deny(f"роль «{user.role.value}» не имеет права на действие {action.value}")

    if patient is None:
        return Decision.allow()

    return _check_object_scope(user, patient)


def _check_object_scope(user: User, patient: Patient) -> Decision:
    """Объектное ограничение: относится ли пациент к зоне ответственности пользователя."""
    match user.role:
        case Role.ADMIN | Role.NURSE:
            # Обзор по всей клинике. У медсестры он ограничен операциями и полями,
            # а не набором пациентов.
            return Decision.allow()
        case Role.DOCTOR:
            if patient.attending_doctor_id != user.id:
                return Decision.deny("пациент закреплён за другим врачом")
            return Decision.allow()
        case Role.PATIENT:
            if patient.user_id != user.id:
                return Decision.deny("доступ только к собственной карте")
            return Decision.allow()


def masked_fields_for(user: User) -> tuple[str, ...]:
    """Какие поля пациента скрыть от этого пользователя.

    Маскирование выполняется на сервере: скрытые значения не покидают бэкенд,
    а не прячутся стилями на клиенте.
    """
    if user.role is Role.NURSE:
        return SENSITIVE_PATIENT_FIELDS
    return ()
