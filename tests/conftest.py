"""Общие фикстуры.

Тесты работают против локальной базы из docker compose. Перед прогоном
данные пересеиваются, поэтому набор всегда одинаковый, а тесты можно
гонять повторно без ручной очистки.
"""

from collections.abc import AsyncIterator

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import delete

from app.api.deps import get_storage
from app.domain.enums import Role
from app.infra.db.models import AuditEventRow
from app.infra.db.session import admin_session_factory
from app.main import app
from scripts.seed import seed


@pytest.fixture(scope="session", autouse=True)
async def prepared_environment() -> None:
    """База и хранилище приводятся в исходное состояние перед прогоном.

    Бакет создаётся здесь, а не через lifespan приложения: под ASGITransport
    события старта не выполняются, а тестам хранилище нужно так же, как рабочему
    процессу.

    Журнал аудита в проде переживает сброс данных (seed его не трогает),
    поэтому здесь он чистится отдельно — под ролью-владельцем, у которой есть
    DELETE. Иначе события копились бы между прогонами, и тесты, считающие
    журнал, проходили бы на старых данных даже при сломанной логике.
    """
    await seed()
    async with admin_session_factory() as session:
        await session.execute(delete(AuditEventRow))
        await session.commit()
    get_storage().ensure_bucket()


@pytest.fixture
async def client() -> AsyncIterator[AsyncClient]:
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as async_client:
        yield async_client


@pytest.fixture
async def token_for(client: AsyncClient):  # type: ignore[no-untyped-def]
    """Токен демо-роли: тот же путь, которым пользуется переключатель на фронте."""

    async def _token(role: Role) -> str:
        response = await client.post("/auth/demo-login", json={"role": role.value})
        assert response.status_code == 200, response.text
        return str(response.json()["access_token"])

    return _token


@pytest.fixture
async def auth_headers(token_for):  # type: ignore[no-untyped-def]
    async def _headers(role: Role) -> dict[str, str]:
        return {"Authorization": f"Bearer {await token_for(role)}"}

    return _headers


@pytest.fixture
async def login_headers(client: AsyncClient):  # type: ignore[no-untyped-def]
    """Заголовки входа по конкретному адресу — для второго врача (Петрова),
    которого нет среди учёток demo-login."""

    async def _headers(email: str, password: str = "demo") -> dict[str, str]:
        response = await client.post("/auth/login", json={"email": email, "password": password})
        assert response.status_code == 200, response.text
        return {"Authorization": f"Bearer {response.json()['access_token']}"}

    return _headers
