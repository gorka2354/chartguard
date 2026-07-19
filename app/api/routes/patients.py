from dataclasses import asdict
from typing import Any
from uuid import UUID

from fastapi import APIRouter, status

from app.api.deps import CurrentUser, PatientServiceDep
from app.api.schemas import (
    AccessDeniedResponse,
    ChartCreateRequest,
    ChartResponse,
    PatientResponse,
)
from app.services.patients import PatientView

router = APIRouter(prefix="/patients", tags=["patients"])

# Описание ответа 403 для OpenAPI: отказ — штатный исход, а не ошибка,
# и он должен быть виден в схеме каждого защищённого эндпоинта.
DENIED: dict[int | str, dict[str, Any]] = {
    status.HTTP_403_FORBIDDEN: {"model": AccessDeniedResponse}
}


def to_response(view: PatientView) -> PatientResponse:
    return PatientResponse(
        id=view.id,
        full_name=view.full_name,
        birth_date=view.birth_date,
        phone=view.phone,
        insurance_policy=view.insurance_policy,
        attending_doctor_id=view.attending_doctor_id,
        masked_fields=list(view.masked_fields),
    )


@router.get("", response_model=list[PatientResponse], responses=DENIED)
async def list_patients(user: CurrentUser, service: PatientServiceDep) -> list[PatientResponse]:
    return [to_response(view) for view in await service.list_patients(user)]


@router.get("/{patient_id}", response_model=PatientResponse, responses=DENIED)
async def get_patient(
    patient_id: UUID, user: CurrentUser, service: PatientServiceDep
) -> PatientResponse:
    return to_response(await service.get_patient(user, patient_id))


@router.get("/{patient_id}/charts", response_model=list[ChartResponse], responses=DENIED)
async def list_charts(
    patient_id: UUID, user: CurrentUser, service: PatientServiceDep
) -> list[ChartResponse]:
    charts = await service.list_charts(user, patient_id)
    return [ChartResponse(**asdict(chart)) for chart in charts]


@router.post(
    "/{patient_id}/charts",
    response_model=ChartResponse,
    status_code=status.HTTP_201_CREATED,
    responses=DENIED,
)
async def create_chart(
    patient_id: UUID,
    payload: ChartCreateRequest,
    user: CurrentUser,
    service: PatientServiceDep,
) -> ChartResponse:
    chart = await service.create_chart(user, patient_id, payload.title, payload.body)
    return ChartResponse(**asdict(chart))
