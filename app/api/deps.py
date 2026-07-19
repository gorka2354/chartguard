from typing import Annotated

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.ext.asyncio import AsyncSession

from app.domain.entities import User
from app.infra.db.session import get_session
from app.infra.storage import FileStorage
from app.repositories.attachments import AttachmentRepository
from app.repositories.patients import PatientRepository
from app.repositories.users import UserRepository
from app.services.attachments import AttachmentService
from app.services.auth import read_token
from app.services.patients import PatientService

bearer = HTTPBearer(auto_error=False)

# Клиент хранилища переиспользуется: создание boto3-клиента заметно дороже
# самого запроса, а состояния между вызовами он не хранит.
_storage: FileStorage | None = None


def get_storage() -> FileStorage:
    global _storage
    if _storage is None:
        _storage = FileStorage()
    return _storage


SessionDep = Annotated[AsyncSession, Depends(get_session)]


async def get_current_user(
    session: SessionDep,
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
) -> User:
    if credentials is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "требуется вход")

    user_id = read_token(credentials.credentials)
    if user_id is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "токен недействителен")

    user = await UserRepository(session).get(user_id)
    if user is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "пользователь не найден")
    return user


CurrentUser = Annotated[User, Depends(get_current_user)]


def get_patient_service(session: SessionDep) -> PatientService:
    return PatientService(PatientRepository(session))


PatientServiceDep = Annotated[PatientService, Depends(get_patient_service)]


def get_attachment_service(session: SessionDep) -> AttachmentService:
    return AttachmentService(
        AttachmentRepository(session), PatientRepository(session), get_storage()
    )


AttachmentServiceDep = Annotated[AttachmentService, Depends(get_attachment_service)]
