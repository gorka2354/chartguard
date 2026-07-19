from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.domain.entities import User
from app.infra.db.models import UserRow


def to_domain(row: UserRow) -> User:
    return User(id=row.id, full_name=row.full_name, email=row.email, role=row.role)


class UserRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def get(self, user_id: UUID) -> User | None:
        row = await self._session.get(UserRow, user_id)
        return to_domain(row) if row else None

    async def get_by_email(self, email: str) -> User | None:
        row = await self._session.scalar(select(UserRow).where(UserRow.email == email))
        return to_domain(row) if row else None

    async def get_password_hash(self, email: str) -> str | None:
        password_hash: str | None = await self._session.scalar(
            select(UserRow.password_hash).where(UserRow.email == email)
        )
        return password_hash

    async def list_all(self) -> list[User]:
        rows = await self._session.scalars(
            select(UserRow).order_by(UserRow.role, UserRow.full_name)
        )
        return [to_domain(row) for row in rows]
