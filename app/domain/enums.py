from enum import StrEnum


class Role(StrEnum):
    """Роли стенда. Каждая демонстрирует свой тип ограничения доступа."""

    ADMIN = "admin"
    DOCTOR = "doctor"  # ограничение по объекту: только свои пациенты
    NURSE = "nurse"  # ограничение по операции (только чтение) и по полю (маскирование)
    PATIENT = "patient"  # ограничение по объекту: только собственная карта


class Action(StrEnum):
    """Действия, которые проходят через слой политик и попадают в журнал."""

    PATIENT_LIST = "patient.list"
    PATIENT_READ = "patient.read"
    CHART_READ = "chart.read"
    CHART_CREATE = "chart.create"
    ATTACHMENT_UPLOAD = "attachment.upload"
    ATTACHMENT_DOWNLOAD = "attachment.download"
    AUDIT_READ = "audit.read"
    USER_MANAGE = "user.manage"


class Outcome(StrEnum):
    """Исход проверки прав. Отказы пишутся в журнал наравне с разрешениями."""

    ALLOWED = "allowed"
    DENIED = "denied"


class ObjectType(StrEnum):
    PATIENT = "patient"
    CHART = "chart"
    ATTACHMENT = "attachment"
    USER = "user"
    AUDIT = "audit"
