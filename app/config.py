from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str = "postgresql+asyncpg://chartguard:chartguard@localhost:5435/chartguard"

    # Демонстрационный стенд: значение по умолчанию фиктивное и лежит в репозитории.
    # В реальном проекте ключ приходит только из секрет-хранилища.
    jwt_secret: str = "demo-only-not-a-real-secret"
    jwt_ttl_minutes: int = 60

    s3_endpoint: str = "http://localhost:9100"
    s3_access_key: str = "chartguard"
    s3_secret_key: str = "chartguard-secret"
    s3_bucket: str = "chartguard-attachments"
    # Короткий TTL — часть демонстрации: ссылка протухает на глазах у зрителя.
    s3_presign_ttl_seconds: int = 60

    # Фиксированный seed: синтетика воспроизводима, «сбросить данные» даёт тот же набор.
    demo_seed: int = 20260719


@lru_cache
def get_settings() -> Settings:
    return Settings()
