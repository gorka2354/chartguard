"""Общие фикстуры.

Тесты работают против локальной базы из docker compose. Перед прогоном
данные пересеиваются, поэтому набор всегда одинаковый, а тесты можно
гонять повторно без ручной очистки.
"""

from collections.abc import AsyncIterator

import pytest
from httpx import ASGITransport, AsyncClient

from app.domain.enums import Role
from app.main import app
from scripts.seed import seed


@pytest.fixture(scope="session", autouse=True)
async def seeded_database() -> None:
    await seed()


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
