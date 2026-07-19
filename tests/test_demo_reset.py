"""Сброс демо-данных.

Эндпоинт существует только ради стенда, но правами он всё равно закрыт:
демонстрационное происхождение — не повод оставлять открытую ручку,
которая стирает данные.
"""

import pytest
from httpx import AsyncClient

from app.domain.enums import Role
from scripts.seed import stable_id

IVANOV_PATIENT = stable_id("patient-1")


@pytest.mark.parametrize("role", [Role.DOCTOR, Role.NURSE, Role.PATIENT])
async def test_reset_is_admin_only(client: AsyncClient, auth_headers, role: Role) -> None:  # type: ignore[no-untyped-def]
    response = await client.post("/demo/reset", headers=await auth_headers(role))
    assert response.status_code == 403


async def test_reset_requires_authentication(client: AsyncClient) -> None:
    assert (await client.post("/demo/reset")).status_code == 401


async def test_admin_reset_restores_initial_state(client: AsyncClient, auth_headers) -> None:  # type: ignore[no-untyped-def]
    doctor = await auth_headers(Role.DOCTOR)
    title = "Запись перед сбросом"
    await client.post(
        f"/patients/{IVANOV_PATIENT}/charts",
        json={"title": title, "body": "Должна исчезнуть после сброса."},
        headers=doctor,
    )

    reset = await client.post("/demo/reset", headers=await auth_headers(Role.ADMIN))
    assert reset.status_code == 204

    charts = await client.get(f"/patients/{IVANOV_PATIENT}/charts", headers=doctor)
    assert title not in {chart["title"] for chart in charts.json()}
    # Пациенты на месте: сброс возвращает исходный набор, а не пустую базу.
    assert len(charts.json()) == 3


async def test_reset_does_not_wipe_audit_log(client: AsyncClient, auth_headers) -> None:  # type: ignore[no-untyped-def]
    """Журнал переживает сброс — иначе обещание неизменяемости было бы ложью.

    Регрессия: seed() удалял audit_events, и любой обладатель admin-токена
    (а его раздаёт demo-login) стирал журнал одним запросом /demo/reset.
    """
    admin = await auth_headers(Role.ADMIN)

    # Порождаем заведомо уникальное событие: отказ доктору на чужой карте.
    other_patient = stable_id("patient-5")
    await client.get(f"/patients/{other_patient}", headers=await auth_headers(Role.DOCTOR))

    before = await client.get(
        "/audit", params={"object_id": str(other_patient), "outcome": "denied"}, headers=admin
    )
    assert before.json(), "подготовительное событие не записалось"

    reset = await client.post("/demo/reset", headers=admin)
    assert reset.status_code == 204

    after = await client.get(
        "/audit", params={"object_id": str(other_patient), "outcome": "denied"}, headers=admin
    )
    assert after.json(), "журнал стёрт сбросом — неизменяемость нарушена"


async def test_reset_itself_is_audited(client: AsyncClient, auth_headers) -> None:  # type: ignore[no-untyped-def]
    """И сам сброс, и попытка сброса без прав должны оставлять след."""
    # Отказ: доктор пытается сбросить.
    await client.post("/demo/reset", headers=await auth_headers(Role.DOCTOR))
    # Разрешение: админ сбрасывает.
    await client.post("/demo/reset", headers=await auth_headers(Role.ADMIN))

    journal = await client.get(
        "/audit", params={"limit": "200"}, headers=await auth_headers(Role.ADMIN)
    )
    manage_events = [item for item in journal.json() if item["action"] == "user.manage"]
    outcomes = {item["outcome"] for item in manage_events}
    assert "denied" in outcomes, "отказ на сброс не записан"
    assert "allowed" in outcomes, "успешный сброс не записан"
