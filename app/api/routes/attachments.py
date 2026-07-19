from dataclasses import asdict
from typing import Annotated, Any
from uuid import UUID

from fastapi import APIRouter, File, HTTPException, UploadFile, status

from app.api.deps import AttachmentServiceDep, CurrentUser
from app.api.schemas import AccessDeniedResponse, AttachmentResponse, DownloadLinkResponse

router = APIRouter(tags=["attachments"])

DENIED: dict[int | str, dict[str, Any]] = {
    status.HTTP_403_FORBIDDEN: {"model": AccessDeniedResponse}
}


@router.get(
    "/charts/{chart_id}/attachments",
    response_model=list[AttachmentResponse],
    responses=DENIED,
)
async def list_attachments(
    chart_id: UUID, user: CurrentUser, service: AttachmentServiceDep
) -> list[AttachmentResponse]:
    attachments = await service.list_for_chart(user, chart_id)
    return [_to_response(item) for item in attachments]


@router.post(
    "/charts/{chart_id}/attachments",
    response_model=AttachmentResponse,
    status_code=status.HTTP_201_CREATED,
    responses=DENIED,
)
async def upload_attachment(
    chart_id: UUID,
    user: CurrentUser,
    service: AttachmentServiceDep,
    file: Annotated[UploadFile, File()],
) -> AttachmentResponse:
    try:
        attachment = await service.upload(
            user=user,
            chart_id=chart_id,
            filename=file.filename or "file",
            content_type=file.content_type or "application/octet-stream",
            data=await file.read(),
        )
    except ValueError as error:
        raise HTTPException(status.HTTP_413_REQUEST_ENTITY_TOO_LARGE, str(error)) from error
    return _to_response(attachment)


@router.get(
    "/attachments/{attachment_id}/link",
    response_model=DownloadLinkResponse,
    responses=DENIED,
    summary="Временная ссылка на скачивание",
)
async def download_link(
    attachment_id: UUID, user: CurrentUser, service: AttachmentServiceDep
) -> DownloadLinkResponse:
    """Права проверяются в момент выдачи ссылки, а не при загрузке файла."""
    link = await service.issue_download_link(user, attachment_id)
    return DownloadLinkResponse(**asdict(link))


def _to_response(attachment: object) -> AttachmentResponse:
    data = asdict(attachment)  # type: ignore[call-overload]
    # Ключ объекта в хранилище наружу не отдаётся: знание адреса не должно
    # давать никаких преимуществ, но и раскрывать его незачем.
    data.pop("storage_key", None)
    return AttachmentResponse(**data)
