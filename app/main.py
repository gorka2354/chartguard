from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from app.api.deps import get_storage
from app.api.routes import attachments, audit, auth, demo, patients
from app.infra.request_context import set_client_ip
from app.services.exceptions import AccessDenied, NotFound
from app.version import get_version


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    # Бакет создаётся при старте: стенд должен подниматься одной командой,
    # без ручной подготовки хранилища.
    get_storage().ensure_bucket()
    yield


app = FastAPI(
    title="ChartGuard",
    description=(
        "Демонстрационный стенд контроля доступа. "
        "Все данные синтетические, любые совпадения случайны."
    ),
    version=get_version(),
    lifespan=lifespan,
)

# Стенд открыт для локального фронта на Vite.
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.exception_handler(AccessDenied)
async def handle_access_denied(_: Request, exc: AccessDenied) -> JSONResponse:
    """Отказ отдаётся с причиной.

    Показывать причину — осознанное решение: стенд существует, чтобы
    объяснять правила доступа. В системе, где сам факт существования
    объекта чувствителен, здесь был бы 404 без подробностей.
    """
    return JSONResponse(
        status_code=status.HTTP_403_FORBIDDEN,
        content={"detail": "доступ запрещён", "reason": exc.reason},
    )


@app.exception_handler(NotFound)
async def handle_not_found(_: Request, exc: NotFound) -> JSONResponse:
    return JSONResponse(
        status_code=status.HTTP_404_NOT_FOUND,
        content={"detail": f"не найдено: {exc.what}"},
    )


@app.middleware("http")
async def remember_client_ip(request: Request, call_next):  # type: ignore[no-untyped-def]
    """Кладёт адрес клиента в контекст, чтобы журнал мог его записать."""
    set_client_ip(request.client.host if request.client else None)
    return await call_next(request)


app.include_router(auth.router)
app.include_router(patients.router)
app.include_router(attachments.router)
app.include_router(audit.router)
app.include_router(demo.router)


@app.get("/health", tags=["service"])
async def health() -> dict[str, str]:
    return {"status": "ok"}


# Собранный фронт раздаётся тем же приложением: одна ссылка, один процесс,
# никакого CORS в продакшене. Монтируется последним, чтобы не перехватывать
# маршруты API. Каталога может не быть при локальной разработке — тогда
# фронт поднимается отдельно через Vite.
_frontend = Path(__file__).resolve().parent.parent / "frontend" / "dist"
if _frontend.is_dir():
    app.mount("/", StaticFiles(directory=_frontend, html=True), name="frontend")
