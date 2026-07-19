from fastapi import APIRouter, HTTPException, status

from app.api.deps import CurrentUser, SessionDep
from app.api.schemas import DemoLoginRequest, LoginRequest, TokenResponse, UserResponse
from app.domain.enums import Role
from app.infra.security import DUMMY_HASH, verify_password
from app.repositories.users import UserRepository
from app.services.auth import issue_token

router = APIRouter(prefix="/auth", tags=["auth"])

# Учётки стенда для входа в один клик.
DEMO_ACCOUNTS: dict[Role, str] = {
    Role.ADMIN: "admin@chartguard.demo",
    Role.DOCTOR: "ivanov@chartguard.demo",
    Role.NURSE: "nurse@chartguard.demo",
    Role.PATIENT: "patient@chartguard.demo",
}


@router.post("/login", response_model=TokenResponse)
async def login(payload: LoginRequest, session: SessionDep) -> TokenResponse:
    repository = UserRepository(session)
    password_hash = await repository.get_password_hash(payload.email)
    user = await repository.get_by_email(payload.email)

    # verify_password вызывается ВСЕГДА, даже когда адреса нет: при отсутствии
    # хеша сравниваем с фиктивным. Иначе argon2 отрабатывал бы только для
    # существующих адресов, и время ответа выдавало бы, кто зарегистрирован.
    password_ok = verify_password(payload.password, password_hash or DUMMY_HASH)

    if user is None or password_hash is None or not password_ok:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "неверный адрес или пароль")

    return TokenResponse(access_token=issue_token(user.id))


@router.post(
    "/demo-login",
    response_model=TokenResponse,
    summary="Вход в один клик (только для стенда)",
)
async def demo_login(payload: DemoLoginRequest, session: SessionDep) -> TokenResponse:
    """Выдаёт токен выбранной демо-роли без пароля.

    Существует только потому, что это демонстрационный стенд: он нужен,
    чтобы посетитель мог переключать роли одной кнопкой и сам увидеть
    разницу в правах. В рабочей системе такого эндпоинта быть не должно.
    """
    user = await UserRepository(session).get_by_email(DEMO_ACCOUNTS[payload.role])
    if user is None:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "демо-данные не загружены")
    return TokenResponse(access_token=issue_token(user.id))


@router.get("/me", response_model=UserResponse)
async def me(user: CurrentUser) -> UserResponse:
    return UserResponse(id=user.id, full_name=user.full_name, email=user.email, role=user.role)
