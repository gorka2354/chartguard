# Фронт собирается отдельным слоем и копируется в финальный образ:
# в рантайме Node не нужен, а слой со сборкой переиспользуется, пока
# не менялись зависимости фронта.
FROM oven/bun:1 AS frontend

WORKDIR /build
COPY frontend/package.json frontend/bun.lock* ./
RUN bun install --frozen-lockfile || bun install
COPY frontend/ ./
# VITE_API_URL намеренно не задаётся: фронт обращается к API относительными
# путями, потому что его раздаёт то же приложение.
RUN bun run build


FROM python:3.12-slim AS runtime

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy

COPY --from=ghcr.io/astral-sh/uv:latest /uv /usr/local/bin/uv

WORKDIR /srv

# Зависимости ставятся до копирования кода: слой переиспользуется,
# пока не менялись pyproject.toml и uv.lock.
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project

COPY app/ ./app/
COPY migrations/ ./migrations/
COPY scripts/ ./scripts/
COPY deploy/ ./deploy/
COPY alembic.ini ./
COPY --from=frontend /build/dist ./frontend/dist

RUN chmod +x ./deploy/entrypoint.sh

RUN uv sync --frozen --no-dev

# Непривилегированный пользователь: процессу в контейнере root не нужен.
RUN useradd --system --create-home --uid 10001 chartguard \
    && chown -R chartguard:chartguard /srv
USER chartguard

ENV PATH="/srv/.venv/bin:$PATH"

EXPOSE 8000

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
