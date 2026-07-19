"""Хранилище файлов (S3-совместимое, локально MinIO).

Бакет закрыт: объекты не читаются по прямому адресу. Единственный способ
получить файл — временная подписанная ссылка, которую выдаёт приложение
после проверки прав. Ссылка живёт минуты, а не бессрочно.

boto3 синхронный. Подписание ссылки — чистая криптография без обращения
к сети, поэтому вызывается напрямую. Загрузка и удаление уходят в поток,
чтобы не блокировать event loop.
"""

import asyncio
from uuid import UUID, uuid4

import boto3
from botocore.client import Config
from botocore.exceptions import ClientError

from app.config import get_settings


class FileStorage:
    def __init__(self) -> None:
        settings = get_settings()
        self._bucket = settings.s3_bucket
        self._ttl = settings.s3_presign_ttl_seconds
        self._client = boto3.client(
            "s3",
            endpoint_url=settings.s3_endpoint,
            aws_access_key_id=settings.s3_access_key,
            aws_secret_access_key=settings.s3_secret_key,
            config=Config(signature_version="s3v4"),
            region_name="us-east-1",
        )

    @property
    def ttl_seconds(self) -> int:
        return self._ttl

    def ensure_bucket(self) -> None:
        try:
            self._client.head_bucket(Bucket=self._bucket)
        except ClientError:
            self._client.create_bucket(Bucket=self._bucket)

    @staticmethod
    def build_key(chart_id: UUID, filename: str) -> str:
        """Ключ объекта неугадываем: даже зная имя файла и карту,
        адрес в хранилище подобрать нельзя."""
        return f"charts/{chart_id}/{uuid4()}/{filename}"

    async def put(self, key: str, data: bytes, content_type: str) -> None:
        await asyncio.to_thread(
            self._client.put_object,
            Bucket=self._bucket,
            Key=key,
            Body=data,
            ContentType=content_type,
        )

    def presigned_url(self, key: str, filename: str) -> str:
        """Подписанная ссылка с ограниченным сроком жизни.

        Подпись считается локально, обращения к хранилищу здесь нет.
        """
        url: str = self._client.generate_presigned_url(
            "get_object",
            Params={
                "Bucket": self._bucket,
                "Key": key,
                "ResponseContentDisposition": f'attachment; filename="{filename}"',
            },
            ExpiresIn=self._ttl,
        )
        return url

    def public_url(self, key: str) -> str:
        """Прямой адрес объекта — без подписи.

        Нужен только демонстрации: этот адрес должен отвечать отказом.
        """
        settings = get_settings()
        return f"{settings.s3_endpoint}/{self._bucket}/{key}"
