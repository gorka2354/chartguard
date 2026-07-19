"""Журнал действий.

Два теста здесь важнее остальных:

* `test_denied_attempt_is_recorded` — отказ должен пережить откат транзакции,
  иначе в журнале останутся только успешные обращения;
* `test_app_role_cannot_modify_audit` и его пара на удаление — неизменяемость
  обеспечена правами роли БД, а не аккуратностью кода.
"""

import pytest
from httpx import AsyncClient
from sqlalchemy import text
from sqlalchemy.exc import ProgrammingError

from app.domain.enums import Role
from app.infra.db.session import session_factory
from scripts.seed import stable_id

PETROV_PATIENT = stable_id("patient-5")
IVANOV_PATIENT = stable_id("patient-1")


class TestRecording:
    async def test_denied_attempt_is_recorded(self, client: AsyncClient, auth_headers) -> None:  # type: ignore[no-untyped-def]
        """Отказ пишется в журнал, хотя транзакция запроса откатывается."""
        denied = await client.get(
            f"/patients/{PETROV_PATIENT}", headers=await auth_headers(Role.DOCTOR)
        )
        assert denied.status_code == 403

        journal = await client.get(
            "/audit",
            params={"object_id": str(PETROV_PATIENT), "outcome": "denied"},
            headers=await auth_headers(Role.ADMIN),
        )
        assert journal.status_code == 200
        events = journal.json()
        assert events, "отказ не попал в журнал"
        assert events[0]["outcome"] == "denied"
        assert events[0]["reason"] == "пациент закреплён за другим врачом"
        assert events[0]["action"] == "patient.read"

    async def test_allowed_action_is_recorded(self, client: AsyncClient, auth_headers) -> None:  # type: ignore[no-untyped-def]
        await client.get(f"/patients/{IVANOV_PATIENT}", headers=await auth_headers(Role.DOCTOR))

        journal = await client.get(
            "/audit",
            params={"object_id": str(IVANOV_PATIENT), "outcome": "allowed"},
            headers=await auth_headers(Role.ADMIN),
        )
        assert journal.json(), "разрешённое действие не попало в журнал"

    async def test_actor_and_ip_are_recorded(self, client: AsyncClient, auth_headers) -> None:  # type: ignore[no-untyped-def]
        await client.get(f"/patients/{IVANOV_PATIENT}", headers=await auth_headers(Role.NURSE))

        journal = await client.get(
            "/audit", params={"limit": 20}, headers=await auth_headers(Role.ADMIN)
        )
        nurse_events = [item for item in journal.json() if item["actor_role"] == "nurse"]
        assert nurse_events
        assert nurse_events[0]["actor_id"] is not None

    async def test_upload_denial_is_recorded(self, client: AsyncClient, auth_headers) -> None:  # type: ignore[no-untyped-def]
        chart_id = stable_id("chart-1-0")
        await client.post(
            f"/charts/{chart_id}/attachments",
            files={"file": ("x.txt", b"data", "text/plain")},
            headers=await auth_headers(Role.NURSE),
        )

        journal = await client.get(
            "/audit",
            params={"object_id": str(chart_id), "outcome": "denied"},
            headers=await auth_headers(Role.ADMIN),
        )
        actions = {item["action"] for item in journal.json()}
        assert "attachment.upload" in actions


class TestReadAccess:
    @pytest.mark.parametrize("role", [Role.DOCTOR, Role.NURSE, Role.PATIENT])
    async def test_only_admin_reads_journal(
        self,
        client: AsyncClient,
        auth_headers,  # type: ignore[no-untyped-def]
        role: Role,
    ) -> None:
        response = await client.get("/audit", headers=await auth_headers(role))
        assert response.status_code == 403

    async def test_admin_reads_journal(self, client: AsyncClient, auth_headers) -> None:  # type: ignore[no-untyped-def]
        response = await client.get("/audit", headers=await auth_headers(Role.ADMIN))
        assert response.status_code == 200

    async def test_denied_journal_read_is_itself_audited(
        self,
        client: AsyncClient,
        auth_headers,  # type: ignore[no-untyped-def]
    ) -> None:
        """Попытка постороннего заглянуть в журнал сама попадает в журнал.

        Регрессия: чтение журнала проверялось через decide() напрямую, минуя
        логгер, поэтому именно этот отказ — ровно тот, ради которого журнал
        и нужен — не оставлял следа.
        """
        await client.get("/audit", headers=await auth_headers(Role.NURSE))

        journal = await client.get(
            "/audit",
            params={"outcome": "denied", "limit": "200"},
            headers=await auth_headers(Role.ADMIN),
        )
        denied_reads = [
            item
            for item in journal.json()
            if item["action"] == "audit.read" and item["actor_role"] == "nurse"
        ]
        assert denied_reads, "отказ на чтение журнала не записан"

    async def test_allowed_journal_read_is_audited(
        self,
        client: AsyncClient,
        auth_headers,  # type: ignore[no-untyped-def]
    ) -> None:
        await client.get("/audit", headers=await auth_headers(Role.ADMIN))

        journal = await client.get(
            "/audit",
            params={"outcome": "allowed", "limit": "200"},
            headers=await auth_headers(Role.ADMIN),
        )
        admin_reads = [item for item in journal.json() if item["action"] == "audit.read"]
        assert admin_reads, "чтение журнала админом не записано"


class TestFilters:
    """Фильтры журнала должны действительно фильтровать.

    Регрессия: любой из фильтров можно было убрать, и тесты оставались
    зелёными — они опирались на сортировку по времени, а не на фильтр.
    Здесь для одного объекта порождаются и разрешение, и отказ, и проверяется,
    что фильтр возвращает только запрошенное, а лишнего в выборке нет.
    """

    async def test_filter_by_outcome_excludes_others(
        self,
        client: AsyncClient,
        auth_headers,  # type: ignore[no-untyped-def]
    ) -> None:
        admin = await auth_headers(Role.ADMIN)
        # allowed: врач читает своего; denied: врач лезет к чужому.
        await client.get(f"/patients/{IVANOV_PATIENT}", headers=await auth_headers(Role.DOCTOR))
        await client.get(f"/patients/{PETROV_PATIENT}", headers=await auth_headers(Role.DOCTOR))

        denied = await client.get(
            "/audit", params={"outcome": "denied", "limit": "200"}, headers=admin
        )
        assert denied.json(), "нет ни одного denied — фильтр вернул пусто"
        assert all(item["outcome"] == "denied" for item in denied.json()), (
            "в выборку denied попали allowed-события"
        )

    async def test_filter_by_object_id_excludes_others(
        self,
        client: AsyncClient,
        auth_headers,  # type: ignore[no-untyped-def]
    ) -> None:
        admin = await auth_headers(Role.ADMIN)
        await client.get(f"/patients/{IVANOV_PATIENT}", headers=await auth_headers(Role.DOCTOR))
        await client.get(f"/patients/{PETROV_PATIENT}", headers=await auth_headers(Role.DOCTOR))

        response = await client.get(
            "/audit", params={"object_id": str(IVANOV_PATIENT), "limit": "200"}, headers=admin
        )
        assert response.json(), "фильтр по object_id вернул пусто"
        assert all(item["object_id"] == str(IVANOV_PATIENT) for item in response.json()), (
            "в выборку по object_id попали чужие объекты"
        )

    async def test_filter_by_actor_id_excludes_others(
        self,
        client: AsyncClient,
        auth_headers,  # type: ignore[no-untyped-def]
    ) -> None:
        admin = await auth_headers(Role.ADMIN)
        # Узнаём id медсестры через её же учётку.
        nurse_headers = await auth_headers(Role.NURSE)
        me = await client.get("/auth/me", headers=nurse_headers)
        nurse_id = me.json()["id"]

        await client.get(f"/patients/{IVANOV_PATIENT}", headers=nurse_headers)
        await client.get(f"/patients/{IVANOV_PATIENT}", headers=await auth_headers(Role.DOCTOR))

        response = await client.get(
            "/audit", params={"actor_id": nurse_id, "limit": "200"}, headers=admin
        )
        assert response.json(), "фильтр по actor_id вернул пусто"
        assert all(item["actor_id"] == nurse_id for item in response.json()), (
            "в выборку по actor_id попали чужие акторы"
        )


class TestClientIp:
    async def test_client_ip_is_recorded(self, auth_headers) -> None:  # type: ignore[no-untyped-def]
        """В журнал пишется адрес клиента, а не None.

        Регрессия: middleware, кладущий адрес в контекст, не был покрыт —
        client_ip можно было не писать вовсе. Здесь адрес задаётся явно
        в транспорте и проверяется, что именно он попал в запись.
        """
        from httpx import ASGITransport
        from httpx import AsyncClient as HttpxClient

        from app.main import app

        transport = ASGITransport(app=app, client=("198.51.100.23", 40000))
        async with HttpxClient(transport=transport, base_url="http://test") as ip_client:
            admin = (await ip_client.post("/auth/demo-login", json={"role": "admin"})).json()[
                "access_token"
            ]
            headers = {"Authorization": f"Bearer {admin}"}
            await ip_client.get("/patients", headers=headers)

            journal = await ip_client.get("/audit", params={"limit": "10"}, headers=headers)
            ips = {item["client_ip"] for item in journal.json()}
        assert "198.51.100.23" in ips, "заданный адрес клиента не записан в журнал"


class TestImmutability:
    """Неизменяемость обеспечена базой, а не кодом."""

    async def test_app_role_cannot_modify_audit(self) -> None:
        async with session_factory() as session:
            with pytest.raises(ProgrammingError) as error:
                await session.execute(text("UPDATE audit_events SET reason = 'подделка'"))
        assert "permission denied" in str(error.value).lower()

    async def test_app_role_cannot_delete_audit(self) -> None:
        async with session_factory() as session:
            with pytest.raises(ProgrammingError) as error:
                await session.execute(text("DELETE FROM audit_events"))
        assert "permission denied" in str(error.value).lower()

    async def test_app_role_can_still_insert_and_read(self) -> None:
        async with session_factory() as session:
            count = await session.scalar(text("SELECT count(*) FROM audit_events"))
        assert count is not None and count > 0
