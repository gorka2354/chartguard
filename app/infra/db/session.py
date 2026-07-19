from collections.abc import AsyncIterator

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.config import get_settings

_settings = get_settings()

engine = create_async_engine(_settings.database_url, echo=False, pool_pre_ping=True)

session_factory = async_sessionmaker(engine, expire_on_commit=False, class_=AsyncSession)

# Соединение владельца схемы: миграции и сид демо-данных. Приложение им
# не пользуется — иначе смысл ограниченной роли пропал бы.
admin_engine = create_async_engine(_settings.admin_database_url, echo=False, pool_pre_ping=True)

admin_session_factory = async_sessionmaker(
    admin_engine, expire_on_commit=False, class_=AsyncSession
)


async def get_session() -> AsyncIterator[AsyncSession]:
    """Зависимость FastAPI: одна транзакция на запрос.

    Запрос, дошедший до конца без исключения, фиксируется; любая ошибка,
    включая отказ по правам, откатывает транзакцию целиком. Без явного
    commit изменения жили бы только внутри запроса и молча пропадали.
    """
    async with session_factory() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise
