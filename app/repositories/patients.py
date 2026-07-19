from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.domain.entities import Chart, Patient
from app.infra.db.models import ChartRow, PatientRow


def to_domain(row: PatientRow) -> Patient:
    return Patient(
        id=row.id,
        full_name=row.full_name,
        birth_date=row.birth_date,
        phone=row.phone,
        insurance_policy=row.insurance_policy,
        attending_doctor_id=row.attending_doctor_id,
        user_id=row.user_id,
    )


def chart_to_domain(row: ChartRow) -> Chart:
    return Chart(
        id=row.id,
        patient_id=row.patient_id,
        author_id=row.author_id,
        title=row.title,
        body=row.body,
        created_at=row.created_at,
    )


class PatientRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def get(self, patient_id: UUID) -> Patient | None:
        row = await self._session.get(PatientRow, patient_id)
        return to_domain(row) if row else None

    async def list_all(self) -> list[Patient]:
        rows = await self._session.scalars(select(PatientRow).order_by(PatientRow.full_name))
        return [to_domain(row) for row in rows]

    async def list_for_doctor(self, doctor_id: UUID) -> list[Patient]:
        rows = await self._session.scalars(
            select(PatientRow)
            .where(PatientRow.attending_doctor_id == doctor_id)
            .order_by(PatientRow.full_name)
        )
        return [to_domain(row) for row in rows]

    async def get_by_user(self, user_id: UUID) -> Patient | None:
        row = await self._session.scalar(select(PatientRow).where(PatientRow.user_id == user_id))
        return to_domain(row) if row else None

    async def list_charts(self, patient_id: UUID) -> list[Chart]:
        rows = await self._session.scalars(
            select(ChartRow)
            .where(ChartRow.patient_id == patient_id)
            .order_by(ChartRow.created_at.desc())
        )
        return [chart_to_domain(row) for row in rows]

    async def get_chart(self, chart_id: UUID) -> Chart | None:
        row = await self._session.get(ChartRow, chart_id)
        return chart_to_domain(row) if row else None

    async def add_chart(self, patient_id: UUID, author_id: UUID, title: str, body: str) -> Chart:
        """Время создания ставит база (server_default), поэтому строка
        перечитывается после вставки — наружу уходит фактическое значение."""
        row = ChartRow(patient_id=patient_id, author_id=author_id, title=title, body=body)
        self._session.add(row)
        await self._session.flush()
        await self._session.refresh(row)
        return chart_to_domain(row)
