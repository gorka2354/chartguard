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
