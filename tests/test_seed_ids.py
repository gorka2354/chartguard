"""Идентификаторы сида должны быть детерминированы.

От этого зависит демо-сценарий с отказом: прямая ссылка на чужой объект
показывается на созвоне, и она не должна меняться после сброса данных.
"""

from app.domain.enums import Action, ObjectType, Outcome, Role
from scripts.seed import stable_id


def test_stable_id_is_deterministic() -> None:
    assert stable_id("patient-1") == stable_id("patient-1")


def test_stable_id_differs_per_name() -> None:
    assert stable_id("patient-1") != stable_id("patient-2")


def test_enum_values_are_snake_case_strings() -> None:
    # В БД хранятся значения, а не имена членов — значения не должны меняться
    # молча, иначе миграции разъедутся с данными.
    assert Role.DOCTOR.value == "doctor"
    assert Action.ATTACHMENT_DOWNLOAD.value == "attachment.download"
    assert Outcome.DENIED.value == "denied"
    assert ObjectType.PATIENT.value == "patient"
