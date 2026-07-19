"""Матрица доступа целиком.

Этот файл — исполняемая версия таблицы прав из README: если правило
изменится молча, тест упадёт.
"""

from datetime import date
from uuid import uuid4

import pytest

from app.domain.entities import Patient, User
from app.domain.enums import Action, Role
from app.services.policies import MASK, decide, masked_fields_for

DOCTOR_IVANOV = User(id=uuid4(), full_name="Иванов", email="i@x", role=Role.DOCTOR)
DOCTOR_PETROV = User(id=uuid4(), full_name="Петров", email="p@x", role=Role.DOCTOR)
ADMIN = User(id=uuid4(), full_name="Админ", email="a@x", role=Role.ADMIN)
NURSE = User(id=uuid4(), full_name="Медсестра", email="n@x", role=Role.NURSE)
PATIENT_USER = User(id=uuid4(), full_name="Волкова", email="v@x", role=Role.PATIENT)


def make_patient(doctor: User, account: User | None = None) -> Patient:
    return Patient(
        id=uuid4(),
        full_name="Пациент",
        birth_date=date(1990, 1, 1),
        phone="8 (900) 000-00-00",
        insurance_policy="1234567890123456",
        attending_doctor_id=doctor.id,
        user_id=account.id if account else None,
    )


OWN_PATIENT = make_patient(DOCTOR_IVANOV)
OTHER_PATIENT = make_patient(DOCTOR_PETROV)
PATIENT_WITH_ACCOUNT = make_patient(DOCTOR_IVANOV, account=PATIENT_USER)


class TestCapabilities:
    """Что роль может делать в принципе, без учёта конкретного объекта."""

    @pytest.mark.parametrize("action", list(Action))
    def test_admin_can_do_everything(self, action: Action) -> None:
        assert decide(ADMIN, action).allowed

    @pytest.mark.parametrize(
        "action",
        [Action.CHART_CREATE, Action.ATTACHMENT_UPLOAD, Action.AUDIT_READ, Action.USER_MANAGE],
    )
    def test_nurse_cannot_modify_anything(self, action: Action) -> None:
        decision = decide(NURSE, action)
        assert not decision.allowed
        assert decision.reason is not None

    @pytest.mark.parametrize(
        "action", [Action.PATIENT_LIST, Action.PATIENT_READ, Action.CHART_READ]
    )
    def test_nurse_can_read(self, action: Action) -> None:
        assert decide(NURSE, action).allowed

    def test_patient_has_no_access_to_patient_list(self) -> None:
        assert not decide(PATIENT_USER, Action.PATIENT_LIST).allowed

    @pytest.mark.parametrize("action", [Action.AUDIT_READ, Action.USER_MANAGE])
    def test_only_admin_reads_audit_and_manages_users(self, action: Action) -> None:
        assert decide(ADMIN, action).allowed
        for user in (DOCTOR_IVANOV, NURSE, PATIENT_USER):
            assert not decide(user, action).allowed


class TestObjectScope:
    """Ограничение по объекту: чей это пациент."""

    def test_doctor_reads_own_patient(self) -> None:
        assert decide(DOCTOR_IVANOV, Action.PATIENT_READ, OWN_PATIENT).allowed

    def test_doctor_denied_on_other_doctors_patient(self) -> None:
        decision = decide(DOCTOR_IVANOV, Action.PATIENT_READ, OTHER_PATIENT)
        assert not decision.allowed
        assert decision.reason == "пациент закреплён за другим врачом"

    def test_doctor_cannot_write_to_other_doctors_patient(self) -> None:
        assert not decide(DOCTOR_IVANOV, Action.CHART_CREATE, OTHER_PATIENT).allowed

    def test_nurse_sees_every_patient(self) -> None:
        assert decide(NURSE, Action.PATIENT_READ, OWN_PATIENT).allowed
        assert decide(NURSE, Action.PATIENT_READ, OTHER_PATIENT).allowed

    def test_admin_sees_every_patient(self) -> None:
        assert decide(ADMIN, Action.PATIENT_READ, OTHER_PATIENT).allowed

    def test_patient_reads_own_chart(self) -> None:
        assert decide(PATIENT_USER, Action.PATIENT_READ, PATIENT_WITH_ACCOUNT).allowed

    def test_patient_denied_on_someone_elses_chart(self) -> None:
        decision = decide(PATIENT_USER, Action.PATIENT_READ, OTHER_PATIENT)
        assert not decision.allowed
        assert decision.reason == "доступ только к собственной карте"

    def test_patient_without_account_is_not_reachable_by_patient_role(self) -> None:
        # У пациента без учётки user_id пуст — совпадения быть не может.
        assert not decide(PATIENT_USER, Action.PATIENT_READ, OWN_PATIENT).allowed


class TestFieldMasking:
    """Ограничение по полю."""

    def test_nurse_gets_sensitive_fields_masked(self) -> None:
        assert masked_fields_for(NURSE) == ("phone", "insurance_policy")

    @pytest.mark.parametrize("user", [ADMIN, DOCTOR_IVANOV, PATIENT_USER])
    def test_others_see_full_data(self, user: User) -> None:
        assert masked_fields_for(user) == ()

    def test_mask_is_not_empty(self) -> None:
        # Пустая маска выглядела бы как отсутствие данных, а не как скрытие.
        assert MASK


class TestCapabilityIsCheckedBeforeObject:
    """Порядок проверок важен для журнала: сначала право на действие."""

    def test_nurse_write_denied_by_capability_not_by_scope(self) -> None:
        # Пациент «свой» с точки зрения обзора, но операция запрещена роли.
        decision = decide(NURSE, Action.CHART_CREATE, OWN_PATIENT)
        assert not decision.allowed
        assert "не имеет права на действие" in (decision.reason or "")
