#!/bin/sh
# Подготовка и запуск приложения в контейнере.
#
# Миграции применяются на каждом старте: они идемпотентны, а стенд должен
# подниматься одной командой. Демо-данные засеиваются только в пустую базу,
# иначе перезапуск контейнера стирал бы журнал вместе с накопленными
# событиями — а именно журнал здесь и показывают.
set -eu

echo "Применяю миграции..."
alembic upgrade head

echo "Проверяю, нужны ли демо-данные..."
python - <<'PYTHON'
import asyncio

from sqlalchemy import func, select

from app.infra.db.models import UserRow
from app.infra.db.session import admin_session_factory
from scripts.seed import seed


async def main() -> None:
    async with admin_session_factory() as session:
        users = await session.scalar(select(func.count()).select_from(UserRow))

    if users:
        print(f"База не пуста ({users} учётных записей) — сид пропущен.")
        return

    print("База пуста — засеиваю демо-данные.")
    await seed()


asyncio.run(main())
PYTHON

echo "Запускаю приложение."
exec uvicorn app.main:app --host 0.0.0.0 --port 8000 --proxy-headers --forwarded-allow-ips='*'
