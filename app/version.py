import tomllib
from functools import lru_cache
from pathlib import Path

_PYPROJECT = Path(__file__).resolve().parent.parent / "pyproject.toml"


@lru_cache
def get_version() -> str:
    """Версия из pyproject.toml — единственный источник, чтобы значение
    в приложении не расходилось с версией пакета."""
    with _PYPROJECT.open("rb") as file:
        return str(tomllib.load(file)["project"]["version"])
