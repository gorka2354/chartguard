"""Файлы выдаются только через проверку прав.

Самый важный тест здесь — `test_direct_storage_url_is_rejected`: он ходит
в само хранилище по прямому адресу и убеждается, что объект не отдаётся.
Без него всё остальное было бы проверкой вежливости, а не защиты.
"""

import httpx
import pytest
from httpx import AsyncClient

from app.domain.enums import Role
from scripts.seed import stable_id

IVANOV_CHART = stable_id("chart-1-0")  # карта пациента врача Иванова
PETROV_CHART = stable_id("chart-5-0")  # карта пациента врача Петрова

FILE = ("analysis.txt", b"synthetic test payload", "text/plain")


async def upload_as(client: AsyncClient, headers: dict[str, str], chart_id: object) -> dict:  # type: ignore[type-arg]
    response = await client.post(
        f"/charts/{chart_id}/attachments",
        files={"file": FILE},
        headers=headers,
    )
    return {"status": response.status_code, "body": response.json()}


class TestUploadPermissions:
    async def test_doctor_uploads_to_own_patient(self, client: AsyncClient, auth_headers) -> None:  # type: ignore[no-untyped-def]
        result = await upload_as(client, await auth_headers(Role.DOCTOR), IVANOV_CHART)
        assert result["status"] == 201
        assert result["body"]["filename"] == "analysis.txt"
        assert result["body"]["size_bytes"] == len(FILE[1])

    async def test_doctor_cannot_upload_to_other_doctors_patient(
        self,
        client: AsyncClient,
        auth_headers,  # type: ignore[no-untyped-def]
    ) -> None:
        result = await upload_as(client, await auth_headers(Role.DOCTOR), PETROV_CHART)
        assert result["status"] == 403
        assert result["body"]["reason"] == "пациент закреплён за другим врачом"

    async def test_nurse_cannot_upload(self, client: AsyncClient, auth_headers) -> None:  # type: ignore[no-untyped-def]
        result = await upload_as(client, await auth_headers(Role.NURSE), IVANOV_CHART)
        assert result["status"] == 403
        assert "не имеет права на действие" in result["body"]["reason"]

    async def test_storage_key_is_never_exposed(self, client: AsyncClient, auth_headers) -> None:  # type: ignore[no-untyped-def]
        result = await upload_as(client, await auth_headers(Role.DOCTOR), IVANOV_CHART)
        assert "storage_key" not in result["body"]


class TestDownloadLink:
    @pytest.fixture
    async def attachment_id(self, client: AsyncClient, auth_headers) -> str:  # type: ignore[no-untyped-def]
        result = await upload_as(client, await auth_headers(Role.DOCTOR), IVANOV_CHART)
        return str(result["body"]["id"])

    async def test_doctor_gets_working_link(
        self,
        client: AsyncClient,
        auth_headers,  # type: ignore[no-untyped-def]
        attachment_id: str,
    ) -> None:
        response = await client.get(
            f"/attachments/{attachment_id}/link", headers=await auth_headers(Role.DOCTOR)
        )
        assert response.status_code == 200
        link = response.json()

        # Ссылка действительно отдаёт файл.
        async with httpx.AsyncClient() as external:
            downloaded = await external.get(link["url"])
        assert downloaded.status_code == 200
        assert downloaded.content == FILE[1]

    async def test_link_is_signed_and_expires(
        self,
        client: AsyncClient,
        auth_headers,  # type: ignore[no-untyped-def]
        attachment_id: str,
    ) -> None:
        response = await client.get(
            f"/attachments/{attachment_id}/link", headers=await auth_headers(Role.DOCTOR)
        )
        link = response.json()
        assert "X-Amz-Signature" in link["url"]
        assert 0 < link["expires_in_seconds"] <= 300

    async def test_direct_storage_url_is_rejected(
        self,
        client: AsyncClient,
        auth_headers,  # type: ignore[no-untyped-def]
        attachment_id: str,
    ) -> None:
        """Прямой адрес объекта не отдаёт файл, даже когда он известен."""
        response = await client.get(
            f"/attachments/{attachment_id}/link", headers=await auth_headers(Role.DOCTOR)
        )
        direct_url = response.json()["direct_url"]

        async with httpx.AsyncClient() as external:
            attempt = await external.get(direct_url)

        assert attempt.status_code == 403
        assert FILE[1] not in attempt.content

    async def test_owning_patient_can_get_link(
        self,
        client: AsyncClient,
        auth_headers,  # type: ignore[no-untyped-def]
        attachment_id: str,
    ) -> None:
        # Пациент из сида закреплён именно за картой Иванова, поэтому ссылку
        # на её вложение он получить может.
        response = await client.get(
            f"/attachments/{attachment_id}/link", headers=await auth_headers(Role.PATIENT)
        )
        assert response.status_code == 200

    async def test_other_doctor_denied_download_link(
        self,
        client: AsyncClient,
        auth_headers,  # type: ignore[no-untyped-def]
        login_headers,  # type: ignore[no-untyped-def]
        attachment_id: str,
    ) -> None:
        """Врач не получает ссылку на вложение чужого пациента.

        Регрессия: выдача ссылки не была покрыта негативным тестом —
        можно было убрать проверку прав из issue_download_link, и ни один
        тест бы не упал. Файл загружен в карту пациента Иванова; ссылку
        запрашивает Петров, у которого нет прав на эту карту.
        """
        petrov = await login_headers("petrov@chartguard.demo")
        response = await client.get(f"/attachments/{attachment_id}/link", headers=petrov)
        assert response.status_code == 403
        assert response.json()["reason"] == "пациент закреплён за другим врачом"

    async def test_denied_download_link_is_audited(
        self,
        client: AsyncClient,
        auth_headers,  # type: ignore[no-untyped-def]
        login_headers,  # type: ignore[no-untyped-def]
        attachment_id: str,
    ) -> None:
        petrov = await login_headers("petrov@chartguard.demo")
        await client.get(f"/attachments/{attachment_id}/link", headers=petrov)

        journal = await client.get(
            "/audit",
            params={"object_id": attachment_id, "outcome": "denied"},
            headers=await auth_headers(Role.ADMIN),
        )
        actions = {item["action"] for item in journal.json()}
        assert "attachment.download" in actions

    async def test_nurse_can_download_but_not_upload(
        self,
        client: AsyncClient,
        auth_headers,  # type: ignore[no-untyped-def]
        attachment_id: str,
    ) -> None:
        link = await client.get(
            f"/attachments/{attachment_id}/link", headers=await auth_headers(Role.NURSE)
        )
        assert link.status_code == 200

        upload = await upload_as(client, await auth_headers(Role.NURSE), IVANOV_CHART)
        assert upload["status"] == 403


class TestListAttachments:
    """Маршрут GET /charts/{id}/attachments — раньше не покрыт ни одним тестом."""

    async def test_doctor_lists_own_chart_attachments(
        self,
        client: AsyncClient,
        auth_headers,  # type: ignore[no-untyped-def]
    ) -> None:
        await upload_as(client, await auth_headers(Role.DOCTOR), IVANOV_CHART)
        response = await client.get(
            f"/charts/{IVANOV_CHART}/attachments", headers=await auth_headers(Role.DOCTOR)
        )
        assert response.status_code == 200
        assert isinstance(response.json(), list)

    async def test_doctor_cannot_list_other_doctors_chart_attachments(
        self,
        client: AsyncClient,
        auth_headers,  # type: ignore[no-untyped-def]
    ) -> None:
        response = await client.get(
            f"/charts/{PETROV_CHART}/attachments", headers=await auth_headers(Role.DOCTOR)
        )
        assert response.status_code == 403
        assert response.json()["reason"] == "пациент закреплён за другим врачом"


class TestSizeLimit:
    async def test_oversized_upload_is_rejected(
        self,
        client: AsyncClient,
        auth_headers,  # type: ignore[no-untyped-def]
        monkeypatch,
    ) -> None:
        """Файл больше лимита получает 413, а не проходит молча.

        Лимит временно уменьшается, чтобы не гонять мегабайты через тест.
        """
        import app.services.attachments as attachments_module

        monkeypatch.setattr(attachments_module, "MAX_FILE_SIZE", 8)
        response = await client.post(
            f"/charts/{IVANOV_CHART}/attachments",
            files={
                "file": ("big.txt", b"this payload is definitely longer than 8 bytes", "text/plain")
            },
            headers=await auth_headers(Role.DOCTOR),
        )
        assert response.status_code == 413


class TestFilenameSanitization:
    async def test_path_traversal_filename_does_not_500(
        self,
        client: AsyncClient,
        auth_headers,  # type: ignore[no-untyped-def]
    ) -> None:
        """Путь в имени файла загружается как 201, а не падает 500-й ошибкой.

        Регрессия: сырое имя попадало в ключ объекта, MinIO отклонял ключ
        с `..`, и необработанный ClientError давал 500 на клиентском вводе.
        """
        response = await client.post(
            f"/charts/{IVANOV_CHART}/attachments",
            files={"file": ("../../../../etc/passwd", b"payload", "text/plain")},
            headers=await auth_headers(Role.DOCTOR),
        )
        assert response.status_code == 201
        # Имя очищено до базового, без пути.
        assert response.json()["filename"] == "passwd"

    def test_safe_filename_strips_path_and_specials(self) -> None:
        from app.infra.storage import FileStorage

        assert FileStorage.safe_filename("../../etc/passwd") == "passwd"
        assert FileStorage.safe_filename("..") == "file"
        assert FileStorage.safe_filename("a/b/c.txt") == "c.txt"
        assert FileStorage.safe_filename("отчёт 2026.pdf") == "отчёт 2026.pdf"
        assert FileStorage.safe_filename("") == "file"
