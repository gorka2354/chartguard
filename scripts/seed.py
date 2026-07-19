"""Заполнение стенда синтетическими данными.

Все данные генерируются здесь и не имеют отношения к реальным людям.
Идентификаторы детерминированы (uuid5 от стабильного имени), поэтому
ссылки в демо-сценариях не меняются между сбросами данных.

Запуск:  uv run python -m scripts.seed
"""

import asyncio
from datetime import UTC, datetime, timedelta
from uuid import NAMESPACE_URL, UUID, uuid5

from faker import Faker
from sqlalchemy import delete
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.domain.enums import Role
from app.infra.db.models import AttachmentRow, ChartRow, PatientRow, UserRow
from app.infra.db.session import admin_session_factory
from app.infra.security import hash_password
from app.infra.storage import FileStorage

DEMO_PASSWORD = "demo"
PATIENTS_PER_DOCTOR = 4
CHARTS_PER_PATIENT = 3

# Синтетическое демо-вложение к первой записи первого пациента.
DEMO_ATTACHMENT_FILENAME = "rezultaty-analizov.txt"
DEMO_ATTACHMENT_BODY = (
    "Синтетический файл-заглушка. Общий анализ крови в пределах нормы.\n"
    "Данные сгенерированы скриптом, любые совпадения случайны.\n"
).encode()


def stable_id(name: str) -> UUID:
    """Детерминированный UUID: один и тот же вход даёт один и тот же id."""
    return uuid5(NAMESPACE_URL, f"chartguard/{name}")


async def _seed_demo_attachment(session: AsyncSession, uploaded_by: UUID) -> None:
    """Кладёт одно вложение к записи chart-1-0 и заливает его в хранилище.

    Ключ объекта детерминирован (без случайного uuid, в отличие от боевой
    загрузки), поэтому повторный сид перезаписывает тот же объект, а не
    оставляет сироту в бакете.
    """
    chart_id = stable_id("chart-1-0")
    storage_key = f"charts/{chart_id}/demo/{DEMO_ATTACHMENT_FILENAME}"

    storage = FileStorage()
    storage.ensure_bucket()
    await storage.put(storage_key, DEMO_ATTACHMENT_BODY, "text/plain")

    session.add(
        AttachmentRow(
            id=stable_id("attachment-demo-1"),
            chart_id=chart_id,
            uploaded_by=uploaded_by,
            filename=DEMO_ATTACHMENT_FILENAME,
            content_type="text/plain",
            size_bytes=len(DEMO_ATTACHMENT_BODY),
            storage_key=storage_key,
        )
    )


# Учётные записи стенда. Пароль у всех одинаковый — это демо.
STAFF = [
    ("admin", "Администратор Стенда", "admin@chartguard.demo", Role.ADMIN),
    ("doctor-ivanov", "Иванов Сергей Петрович", "ivanov@chartguard.demo", Role.DOCTOR),
    ("doctor-petrov", "Петров Андрей Николаевич", "petrov@chartguard.demo", Role.DOCTOR),
    ("nurse", "Соколова Мария Ивановна", "nurse@chartguard.demo", Role.NURSE),
]

CHART_TITLES = [
    "Первичный осмотр",
    "Повторный приём",
    "Результаты анализов",
    "Назначение терапии",
    "Контрольный осмотр",
]


async def seed() -> None:
    settings = get_settings()
    fake = Faker("ru_RU")
    Faker.seed(settings.demo_seed)

    # Сид идёт под владельцем схемы, потому что пересоздаёт учётные записи
    # и очищает таблицы — у роли приложения таких прав нет.
    #
    # Журнал аудита НЕ трогается намеренно: он переживает сброс демо-данных.
    # Иначе обещание неизменяемости было бы ложью — админ через сброс стирал
    # бы историю. object_id и actor_id в журнале без внешних ключей, поэтому
    # удаление пациентов и учёток не оставляет висячих ссылок, а stable_id
    # сохраняет соответствие старых записей журнала пересозданным объектам.
    async with admin_session_factory() as session:
        # Порядок удаления обратен порядку зависимостей. audit_events здесь нет.
        for table in (AttachmentRow, ChartRow, PatientRow, UserRow):
            await session.execute(delete(table))
        await session.flush()

        password_hash = hash_password(DEMO_PASSWORD)
        doctors = [stable_id("doctor-ivanov"), stable_id("doctor-petrov")]
        patient_user_id = stable_id("patient-user-1")
        patient_user_name = "Волкова Анна Дмитриевна"

        # Фаза 1: учётные записи. Вставляются до всего остального, потому что
        # на них ссылаются и пациенты, и записи в картах.
        for slug, full_name, email, role in STAFF:
            session.add(
                UserRow(
                    id=stable_id(slug),
                    full_name=full_name,
                    email=email,
                    password_hash=password_hash,
                    role=role,
                )
            )
        session.add(
            UserRow(
                id=patient_user_id,
                full_name=patient_user_name,
                email="patient@chartguard.demo",
                password_hash=password_hash,
                role=Role.PATIENT,
            )
        )
        await session.flush()

        # Фаза 2: пациенты, распределённые между врачами поровну.
        patient_index = 0
        for doctor_id in doctors:
            for _ in range(PATIENTS_PER_DOCTOR):
                patient_index += 1
                is_demo_patient = patient_index == 1
                session.add(
                    PatientRow(
                        id=stable_id(f"patient-{patient_index}"),
                        full_name=patient_user_name if is_demo_patient else fake.name(),
                        birth_date=fake.date_of_birth(minimum_age=18, maximum_age=85),
                        phone=fake.phone_number(),
                        insurance_policy=fake.numerify("################"),
                        attending_doctor_id=doctor_id,
                        # Учётка заводится только первому — он демонстрирует роль PATIENT.
                        user_id=patient_user_id if is_demo_patient else None,
                    )
                )
        await session.flush()

        # Фаза 3: записи в картах.
        patient_index = 0
        for doctor_id in doctors:
            for _ in range(PATIENTS_PER_DOCTOR):
                patient_index += 1
                for chart_number in range(CHARTS_PER_PATIENT):
                    session.add(
                        ChartRow(
                            id=stable_id(f"chart-{patient_index}-{chart_number}"),
                            patient_id=stable_id(f"patient-{patient_index}"),
                            author_id=doctor_id,
                            title=CHART_TITLES[chart_number % len(CHART_TITLES)],
                            body=fake.paragraph(nb_sentences=4),
                            created_at=datetime.now(UTC) - timedelta(days=chart_number * 14),
                        )
                    )
        await session.flush()

        # Фаза 4: одно демонстрационное вложение к первой записи, чтобы файловый
        # сценарий работал сразу, без ручной загрузки. Ключ детерминирован —
        # пересид перезаписывает тот же объект, а не плодит сирот в хранилище.
        await _seed_demo_attachment(session, uploaded_by=doctors[0])

        await session.commit()

    print(
        f"Сид готов: {len(STAFF) + 1} учётных записей, {patient_index} пациентов, "
        f"{patient_index * CHARTS_PER_PATIENT} записей в картах."
    )
    print(f"Пароль у всех: {DEMO_PASSWORD}")


if __name__ == "__main__":
    asyncio.run(seed())
