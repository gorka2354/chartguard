from functools import lru_cache
from typing import Annotated

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    # Приложение работает под ограниченной ролью: на журнале аудита у неё
    # есть только SELECT и INSERT. Изменить или удалить запись журнала
    # нельзя даже из кода — это запрещено на уровне БД.
    database_url: str = (
        "postgresql+asyncpg://chartguard_app:chartguard_app@localhost:5435/chartguard"
    )

    # Владелец схемы: миграции и сид демо-данных. Права шире, поэтому
    # используется только административными скриптами, не приложением.
    admin_database_url: str = "postgresql+asyncpg://chartguard:chartguard@localhost:5435/chartguard"

    # Обязательный, без рабочего значения по умолчанию: приложение не должно
    # молча подниматься со слабым встроенным ключом. Локально задаётся в .env
    # (см. .env.example), в проде — только из окружения/секрет-хранилища.
    # Минимум 32 байта — требование HS256 (RFC 7518, раздел 3.2).
    jwt_secret: Annotated[str, Field(min_length=32)]
    jwt_ttl_minutes: int = 60

    # Адрес, по которому приложение ходит в хранилище (внутри сети Docker).
    s3_endpoint: str = "http://localhost:9100"

    # Адрес, который попадает в подписанную ссылку. Отличается от внутреннего,
    # когда хранилище доступно клиенту под другим именем: подпись SigV4
    # включает хост, поэтому ссылка на «minio:9000» не откроется в браузере.
    # Пусто — значит совпадает с внутренним.
    s3_public_endpoint: str = ""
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
