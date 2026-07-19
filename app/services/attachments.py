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
from app.domain.enums import Action, Outcome
from app.infra.storage import FileStorage
from app.repositories.attachments import AttachmentRepository
from app.repositories.patients import PatientRepository
from app.services.audit import AuditLogger, object_type_for
from app.services.exceptions import AccessDenied, NotFound
from app.services.policies import decide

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
        audit: AuditLogger,
    ) -> None:
        self._attachments = attachments
        self._patients = patients
        self._storage = storage
        self._audit = audit

    async def list_for_chart(self, user: User, chart_id: UUID) -> list[Attachment]:
        patient = await self._patient_of_chart(chart_id)
        await self._require(user, Action.CHART_READ, patient, object_id=chart_id)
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
        await self._require(user, Action.ATTACHMENT_UPLOAD, patient, object_id=chart_id)

        if len(data) > MAX_FILE_SIZE:
            raise ValueError(f"файл больше {MAX_FILE_SIZE // 1024 // 1024} МБ")

        key = self._storage.build_key(chart_id, filename)
        await self._storage.put(key, data, content_type)

        return await self._attachments.add(
            chart_id=chart_id,
            uploaded_by=user.id,
            filename=filename,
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
        await self._require(user, Action.ATTACHMENT_DOWNLOAD, patient, object_id=attachment_id)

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

    async def _require(self, user: User, action: Action, patient: Patient, object_id: UUID) -> None:
        """Проверка права и запись результата в журнал.

        В журнал идёт идентификатор конкретного объекта (записи или вложения),
        а не пациента: расследовать инцидент нужно по тому, к чему обращались.
        """
        decision = decide(user, action, patient)
        await self._audit.record(
            actor=user,
            action=action,
            object_type=object_type_for(action),
            object_id=object_id,
            outcome=Outcome.ALLOWED if decision.allowed else Outcome.DENIED,
            reason=decision.reason,
        )
        if not decision.allowed:
            raise AccessDenied(decision.reason or "доступ запрещён")
