"""restricted app role for append-only audit

Журнал аудита неизменяем не по соглашению в коде, а по правам в базе:
роль, под которой работает приложение, физически не может выполнить
UPDATE или DELETE над audit_events. Ошибка в коде, скомпрометированный
токен администратора и злонамеренный разработчик здесь одинаково бессильны.

Revision ID: 7e8ca4616545
Revises: fe411850522b
Create Date: 2026-07-19 15:18:48.116975
"""

import os
from collections.abc import Sequence

from alembic import op

revision: str = "7e8ca4616545"
down_revision: str | Sequence[str] | None = "fe411850522b"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

APP_ROLE = "chartguard_app"
# Значение по умолчанию — для локального стенда, который должен подниматься
# одной командой. В развёрнутой установке пароль приходит из окружения.
APP_PASSWORD = os.environ.get("APP_DB_PASSWORD", "chartguard_app")

WRITABLE_TABLES = ("users", "patients", "charts", "attachments")


def upgrade() -> None:
    # Пароль задаётся и при создании, и при повторном применении: иначе
    # развёрнутая установка с другим паролем не смогла бы подключиться.
    op.execute(
        f"""
        DO $$
        BEGIN
            IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = '{APP_ROLE}') THEN
                CREATE ROLE {APP_ROLE} LOGIN PASSWORD '{APP_PASSWORD}';
            ELSE
                ALTER ROLE {APP_ROLE} WITH LOGIN PASSWORD '{APP_PASSWORD}';
            END IF;
        END
        $$;
        """
    )

    op.execute(f"GRANT USAGE ON SCHEMA public TO {APP_ROLE}")

    for table in WRITABLE_TABLES:
        op.execute(f"GRANT SELECT, INSERT, UPDATE, DELETE ON {table} TO {APP_ROLE}")

    # Журнал: добавлять и читать можно, изменять и удалять — нет.
    op.execute(f"GRANT SELECT, INSERT ON audit_events TO {APP_ROLE}")
    op.execute(f"REVOKE UPDATE, DELETE, TRUNCATE ON audit_events FROM {APP_ROLE}")

    # Служебная таблица Alembic приложению не нужна вовсе.
    op.execute(f"REVOKE ALL ON alembic_version FROM {APP_ROLE}")


def downgrade() -> None:
    for table in (*WRITABLE_TABLES, "audit_events"):
        op.execute(f"REVOKE ALL ON {table} FROM {APP_ROLE}")
    op.execute(f"REVOKE USAGE ON SCHEMA public FROM {APP_ROLE}")
    # Роль не удаляется: она может владеть объектами в других базах кластера.
