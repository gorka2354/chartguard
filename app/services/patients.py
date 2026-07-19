"""Сценарии работы с пациентами.

Каждый публичный метод сначала спрашивает `decide(...)` и только потом
трогает данные. Маскирование применяется здесь же: наружу отдаётся
`PatientView`, в котором скрытые поля уже заменены, поэтому реальные
значения физически не доходят до HTTP-слоя.
"""

from dataclasses import dataclass
from datetime import date
from uuid import UUID

from app.domain.entities import Chart, Patient, User
from app.domain.enums import Action, Outcome, Role
from app.repositories.patients import PatientRepository
from app.services.audit import AuditLogger, object_type_for
from app.services.exceptions import AccessDenied, NotFound
from app.services.policies import MASK, decide, masked_fields_for


@dataclass(frozen=True, slots=True)
class PatientView:
    id: UUID
    full_name: str
    birth_date: date
    phone: str
    insurance_policy: str
    attending_doctor_id: UUID
    # Что именно скрыто — фронт показывает подсказку, а не гадает по «•••».
    masked_fields: tuple[str, ...]


def _to_view(patient: Patient, user: User) -> PatientView:
    masked = masked_fields_for(user)
    return PatientView(
        id=patient.id,
        full_name=patient.full_name,
        birth_date=patient.birth_date,
        phone=MASK if "phone" in masked else patient.phone,
        insurance_policy=MASK if "insurance_policy" in masked else patient.insurance_policy,
        attending_doctor_id=patient.attending_doctor_id,
        masked_fields=masked,
    )


class PatientService:
    def __init__(self, repository: PatientRepository, audit: AuditLogger) -> None:
        self._repository = repository
        self._audit = audit

    async def list_patients(self, user: User) -> list[PatientView]:
        await self._require(user, Action.PATIENT_LIST, patient=None)

        # Врач получает выборку по своей зоне ответственности на уровне запроса,
        # а не фильтрацией уже загруженного списка.
        if user.role is Role.DOCTOR:
            patients = await self._repository.list_for_doctor(user.id)
        else:
            patients = await self._repository.list_all()

        return [_to_view(patient, user) for patient in patients]

    async def get_patient(self, user: User, patient_id: UUID) -> PatientView:
        patient = await self._require_patient(patient_id)
        await self._require(user, Action.PATIENT_READ, patient)
        return _to_view(patient, user)

    async def list_charts(self, user: User, patient_id: UUID) -> list[Chart]:
        patient = await self._require_patient(patient_id)
        await self._require(user, Action.CHART_READ, patient)
        return await self._repository.list_charts(patient_id)

    async def create_chart(self, user: User, patient_id: UUID, title: str, body: str) -> Chart:
        patient = await self._require_patient(patient_id)
        await self._require(user, Action.CHART_CREATE, patient)
        return await self._repository.add_chart(
            patient_id=patient_id, author_id=user.id, title=title, body=body
        )

    async def _require_patient(self, patient_id: UUID) -> Patient:
        patient = await self._repository.get(patient_id)
        if patient is None:
            raise NotFound("пациент")
        return patient

    async def _require(self, user: User, action: Action, patient: Patient | None) -> None:
        """Проверка права и запись результата в журнал — одним движением.

        И разрешение, и отказ попадают в журнал: журнал, в котором видны
        только успешные обращения, бесполезен ровно тогда, когда нужен.
        """
        decision = decide(user, action, patient)
        await self._audit.record(
            actor=user,
            action=action,
            object_type=object_type_for(action),
            object_id=patient.id if patient else None,
            outcome=Outcome.ALLOWED if decision.allowed else Outcome.DENIED,
            reason=decision.reason,
        )
        if not decision.allowed:
            raise AccessDenied(decision.reason or "доступ запрещён")
