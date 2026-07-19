from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.domain.entities import Attachment
from app.infra.db.models import AttachmentRow


def to_domain(row: AttachmentRow) -> Attachment:
    return Attachment(
        id=row.id,
        chart_id=row.chart_id,
        uploaded_by=row.uploaded_by,
        filename=row.filename,
        content_type=row.content_type,
        size_bytes=row.size_bytes,
        storage_key=row.storage_key,
        created_at=row.created_at,
    )


class AttachmentRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def get(self, attachment_id: UUID) -> Attachment | None:
        row = await self._session.get(AttachmentRow, attachment_id)
        return to_domain(row) if row else None

    async def list_for_chart(self, chart_id: UUID) -> list[Attachment]:
        rows = await self._session.scalars(
            select(AttachmentRow)
            .where(AttachmentRow.chart_id == chart_id)
            .order_by(AttachmentRow.created_at.desc())
        )
        return [to_domain(row) for row in rows]

    async def add(
        self,
        chart_id: UUID,
        uploaded_by: UUID,
        filename: str,
        content_type: str,
        size_bytes: int,
        storage_key: str,
    ) -> Attachment:
        row = AttachmentRow(
            chart_id=chart_id,
            uploaded_by=uploaded_by,
            filename=filename,
            content_type=content_type,
            size_bytes=size_bytes,
            storage_key=storage_key,
        )
        self._session.add(row)
        await self._session.flush()
        await self._session.refresh(row)
        return to_domain(row)
