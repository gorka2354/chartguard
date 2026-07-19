"""Проверки поверх HTTP — те самые сценарии, которые показываются на созвоне.

Тесты политик (test_policies.py) проверяют правила в изоляции. Здесь важно
другое: что правила действительно применяются на пути запроса и что наружу
не утекает ничего лишнего.
"""

from httpx import AsyncClient

from app.domain.enums import Role
from app.services.policies import MASK
from scripts.seed import stable_id

# Пациент №1 закреплён за Ивановым, №5 — за Петровым (см. scripts/seed.py).
IVANOV_PATIENT = stable_id("patient-1")
PETROV_PATIENT = stable_id("patient-5")


class TestAuthentication:
    async def test_anonymous_is_rejected(self, client: AsyncClient) -> None:
        response = await client.get("/patients")
        assert response.status_code == 401

    async def test_broken_token_is_rejected(self, client: AsyncClient) -> None:
        response = await client.get("/patients", headers={"Authorization": "Bearer not-a-token"})
        assert response.status_code == 401

    async def test_demo_login_returns_requested_role(
        self, client: AsyncClient, auth_headers
    ) -> None:  # type: ignore[no-untyped-def]
        response = await client.get("/auth/me", headers=await auth_headers(Role.NURSE))
        assert response.status_code == 200
        assert response.json()["role"] == "nurse"


class TestObjectScope:
    """Ограничение по объекту — сценарий с отказом."""

    async def test_doctor_sees_only_own_patients(self, client: AsyncClient, auth_headers) -> None:  # type: ignore[no-untyped-def]
        response = await client.get("/patients", headers=await auth_headers(Role.DOCTOR))
        assert response.status_code == 200
        ids = {item["id"] for item in response.json()}
        assert str(IVANOV_PATIENT) in ids
        assert str(PETROV_PATIENT) not in ids

    async def test_doctor_denied_on_other_doctors_patient(
        self,
        client: AsyncClient,
        auth_headers,  # type: ignore[no-untyped-def]
    ) -> None:
        response = await client.get(
            f"/patients/{PETROV_PATIENT}", headers=await auth_headers(Role.DOCTOR)
        )
        assert response.status_code == 403
        assert response.json()["reason"] == "пациент закреплён за другим врачом"

    async def test_denied_response_leaks_no_patient_data(
        self,
        client: AsyncClient,
        auth_headers,  # type: ignore[no-untyped-def]
    ) -> None:
        response = await client.get(
            f"/patients/{PETROV_PATIENT}", headers=await auth_headers(Role.DOCTOR)
        )
        body = response.json()
        assert set(body) == {"detail", "reason"}

    async def test_admin_sees_all_patients(self, client: AsyncClient, auth_headers) -> None:  # type: ignore[no-untyped-def]
        response = await client.get("/patients", headers=await auth_headers(Role.ADMIN))
        assert len(response.json()) == 8

    async def test_patient_role_cannot_list_patients(
        self,
        client: AsyncClient,
        auth_headers,  # type: ignore[no-untyped-def]
    ) -> None:
        response = await client.get("/patients", headers=await auth_headers(Role.PATIENT))
        assert response.status_code == 403

    async def test_patient_reads_only_own_card(self, client: AsyncClient, auth_headers) -> None:  # type: ignore[no-untyped-def]
        headers = await auth_headers(Role.PATIENT)
        own = await client.get(f"/patients/{IVANOV_PATIENT}", headers=headers)
        other = await client.get(f"/patients/{PETROV_PATIENT}", headers=headers)
        assert own.status_code == 200
        assert other.status_code == 403

    async def test_doctor_cannot_read_other_doctors_charts(
        self,
        client: AsyncClient,
        auth_headers,  # type: ignore[no-untyped-def]
    ) -> None:
        """Объектное ограничение распространяется и на записи в карте.

        Регрессия: чтение карт не было покрыто негативным тестом —
        можно было убрать проверку scope из list_charts, и никто бы не заметил.
        """
        response = await client.get(
            f"/patients/{PETROV_PATIENT}/charts", headers=await auth_headers(Role.DOCTOR)
        )
        assert response.status_code == 403
        assert response.json()["reason"] == "пациент закреплён за другим врачом"


class TestOperationScope:
    """Ограничение по операции — медсестра не меняет данные."""

    async def test_nurse_can_read_charts(self, client: AsyncClient, auth_headers) -> None:  # type: ignore[no-untyped-def]
        response = await client.get(
            f"/patients/{IVANOV_PATIENT}/charts", headers=await auth_headers(Role.NURSE)
        )
        assert response.status_code == 200
        assert len(response.json()) == 3

    async def test_nurse_cannot_create_chart(self, client: AsyncClient, auth_headers) -> None:  # type: ignore[no-untyped-def]
        response = await client.post(
            f"/patients/{IVANOV_PATIENT}/charts",
            json={"title": "Попытка записи", "body": "Не должно пройти"},
            headers=await auth_headers(Role.NURSE),
        )
        assert response.status_code == 403
        assert "не имеет права на действие" in response.json()["reason"]

    async def test_doctor_creates_chart_for_own_patient(
        self,
        client: AsyncClient,
        auth_headers,  # type: ignore[no-untyped-def]
    ) -> None:
        response = await client.post(
            f"/patients/{IVANOV_PATIENT}/charts",
            json={"title": "Контрольный осмотр", "body": "Состояние стабильное."},
            headers=await auth_headers(Role.DOCTOR),
        )
        assert response.status_code == 201
        # Время создания ставит база, а не клиент.
        assert response.json()["created_at"]

    async def test_created_chart_survives_the_request(
        self,
        client: AsyncClient,
        auth_headers,  # type: ignore[no-untyped-def]
    ) -> None:
        """Запись должна остаться в базе после завершения запроса.

        Регрессия: сессия делала flush без commit, поэтому ответ выглядел
        успешным, а данные исчезали вместе с транзакцией.
        """
        headers = await auth_headers(Role.DOCTOR)
        title = "Проверка сохранности"

        created = await client.post(
            f"/patients/{IVANOV_PATIENT}/charts",
            json={"title": title, "body": "Запись должна пережить запрос."},
            headers=headers,
        )
        assert created.status_code == 201

        listed = await client.get(f"/patients/{IVANOV_PATIENT}/charts", headers=headers)
        assert title in {chart["title"] for chart in listed.json()}


class TestFieldScope:
    """Ограничение по полю — маскирование выполняется на сервере."""

    async def test_nurse_never_receives_sensitive_values(
        self,
        client: AsyncClient,
        auth_headers,  # type: ignore[no-untyped-def]
    ) -> None:
        response = await client.get(
            f"/patients/{IVANOV_PATIENT}", headers=await auth_headers(Role.NURSE)
        )
        body = response.json()
        assert body["phone"] == MASK
        assert body["insurance_policy"] == MASK
        assert set(body["masked_fields"]) == {"phone", "insurance_policy"}

    async def test_doctor_receives_real_values(self, client: AsyncClient, auth_headers) -> None:  # type: ignore[no-untyped-def]
        response = await client.get(
            f"/patients/{IVANOV_PATIENT}", headers=await auth_headers(Role.DOCTOR)
        )
        body = response.json()
        assert body["phone"] != MASK
        assert body["masked_fields"] == []

    async def test_masked_value_is_absent_from_raw_payload(
        self,
        client: AsyncClient,
        auth_headers,  # type: ignore[no-untyped-def]
    ) -> None:
        """Скрытое значение не должно встречаться в теле ответа ни в каком виде."""
        doctor = await client.get(
            f"/patients/{IVANOV_PATIENT}", headers=await auth_headers(Role.DOCTOR)
        )
        real_phone = doctor.json()["phone"]
        real_policy = doctor.json()["insurance_policy"]

        nurse = await client.get(
            f"/patients/{IVANOV_PATIENT}", headers=await auth_headers(Role.NURSE)
        )
        # Оба скрытых поля отсутствуют в сыром теле — не только телефон,
        # но и номер полиса, который держался на одном тесте.
        assert real_phone not in nurse.text
        assert real_policy not in nurse.text
