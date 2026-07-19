"""Данные запроса, нужные журналу, но не относящиеся к предметной области.

Адрес клиента знает только HTTP-слой, а записывает его сервисный. Тащить
объект запроса вглубь приложения ради одного поля — плохой обмен, поэтому
он кладётся в контекст задачи и читается там, где нужен.
"""

from contextvars import ContextVar

_client_ip: ContextVar[str | None] = ContextVar("client_ip", default=None)


def set_client_ip(value: str | None) -> None:
    _client_ip.set(value)


def get_client_ip() -> str | None:
    return _client_ip.get()
