from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerifyMismatchError

_hasher = PasswordHasher()

# Настоящий argon2-хеш от фиктивного пароля. Нужен, чтобы при входе под
# несуществующим адресом всё равно выполнялось полноценное сравнение —
# иначе время ответа выдавало бы, какие адреса зарегистрированы.
# Вычисляется один раз при импорте.
DUMMY_HASH = _hasher.hash("timing-equalizer-not-a-real-password")


def hash_password(plain: str) -> str:
    return _hasher.hash(plain)


def verify_password(plain: str, hashed: str) -> bool:
    """Проверяет пароль. Любой неуспех — несовпадение или испорченный хеш —
    возвращает False, а не бросает: вызывающему нужен ответ да/нет."""
    try:
        return _hasher.verify(hashed, plain)
    except (VerifyMismatchError, InvalidHashError):
        return False
