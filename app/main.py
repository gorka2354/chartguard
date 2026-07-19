from fastapi import FastAPI

app = FastAPI(
    title="ChartGuard",
    description=(
        "Демонстрационный стенд контроля доступа. "
        "Все данные синтетические, любые совпадения случайны."
    ),
    version="0.1.0",
)


@app.get("/health", tags=["service"])
async def health() -> dict[str, str]:
    return {"status": "ok"}
