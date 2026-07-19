"""Файлы, доступные только через проверку прав.

Ключевой момент, ради которого этот слой существует: право проверяется
в момент выдачи ссылки, а не в момент загрузки файла. Ссылка, выданная
врачу вчера, не превращается в вечный публичный адрес — она протухает
через минуту, а сам объект в хранилище недоступен напрямую.

Доступ к вложению сводится к доступу к пациенту: вложение принадлежит
записи, запись принадлежит пациенту. Права проверяются по пациенту.
"""

from dataclasses import dataclass
from uuid import UUID

from app.domain.entities import Attachment, Patient, User
from app.domain.enums import Action
from app.infra.storage import FileStorage
from app.repositories.attachments import AttachmentRepository
from app.repositories.patients import PatientRepository
from app.services.access import AccessGuard
from app.services.exceptions import NotFound

# Ограничение размера — защита от переполнения диска стенда.
MAX_FILE_SIZE = 5 * 1024 * 1024


@dataclass(frozen=True, slots=True)
class DownloadLink:
    url: str
    expires_in_seconds: int
    # Прямой адрес объекта: показывается на стенде, чтобы можно было
    # убедиться, что он не открывается.
    direct_url: str


class AttachmentService:
    def __init__(
        self,
        attachments: AttachmentRepository,
        patients: PatientRepository,
        storage: FileStorage,
        guard: AccessGuard,
    ) -> None:
        self._attachments = attachments
        self._patients = patients
        self._storage = storage
        self._guard = guard

    async def list_for_chart(self, user: User, chart_id: UUID) -> list[Attachment]:
        patient = await self._patient_of_chart(chart_id)
        await self._guard.require(user, Action.CHART_READ, patient=patient, object_id=chart_id)
        return await self._attachments.list_for_chart(chart_id)

    async def upload(
        self,
        user: User,
        chart_id: UUID,
        filename: str,
        content_type: str,
        data: bytes,
    ) -> Attachment:
        patient = await self._patient_of_chart(chart_id)
        await self._guard.require(
            user, Action.ATTACHMENT_UPLOAD, patient=patient, object_id=chart_id
        )

        if len(data) > MAX_FILE_SIZE:
            raise ValueError(f"файл больше {MAX_FILE_SIZE // 1024 // 1024} МБ")

        # Очищенное имя используется и в ключе, и в записи БД: клиент не должен
        # уметь протащить путь ни в хранилище, ни в отдаваемое имя файла.
        clean_name = self._storage.safe_filename(filename)
        key = self._storage.build_key(chart_id, clean_name)
        await self._storage.put(key, data, content_type)

        return await self._attachments.add(
            chart_id=chart_id,
            uploaded_by=user.id,
            filename=clean_name,
            content_type=content_type,
            size_bytes=len(data),
            storage_key=key,
        )

    async def issue_download_link(self, user: User, attachment_id: UUID) -> DownloadLink:
        attachment = await self._attachments.get(attachment_id)
        if attachment is None:
            raise NotFound("вложение")

        patient = await self._patient_of_chart(attachment.chart_id)
        # Права проверяются здесь, при каждой выдаче ссылки — и каждая
        # выдача попадает в журнал под id самого вложения.
        await self._guard.require(
            user, Action.ATTACHMENT_DOWNLOAD, patient=patient, object_id=attachment_id
        )

        return DownloadLink(
            url=self._storage.presigned_url(attachment.storage_key, attachment.filename),
            expires_in_seconds=self._storage.ttl_seconds,
            direct_url=self._storage.public_url(attachment.storage_key),
        )

    async def _patient_of_chart(self, chart_id: UUID) -> Patient:
        chart = await self._patients.get_chart(chart_id)
        if chart is None:
            raise NotFound("запись в карте")
        patient = await self._patients.get(chart.patient_id)
        if patient is None:
            raise NotFound("пациент")
        return patient
