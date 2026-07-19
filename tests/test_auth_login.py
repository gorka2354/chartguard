"""Вход по паролю (`/auth/login`).

Раньше этот путь не был покрыт вообще — а именно в нём жила сломанная
защита от перечисления адресов по времени ответа. Здесь проверяется
поведение входа и то, что сравнение пароля выполняется в обеих ветках.
"""

import app.api.routes.auth as auth_module
from app.infra.security import DUMMY_HASH, verify_password

DOCTOR_EMAIL = "ivanov@chartguard.demo"
DEMO_PASSWORD = "demo"


class TestLoginBehaviour:
    async def test_correct_credentials_return_token(self, client) -> None:  # type: ignore[no-untyped-def]
        response = await client.post(
            "/auth/login", json={"email": DOCTOR_EMAIL, "password": DEMO_PASSWORD}
        )
        assert response.status_code == 200
        assert response.json()["access_token"]

    async def test_wrong_password_is_rejected(self, client) -> None:  # type: ignore[no-untyped-def]
        response = await client.post(
            "/auth/login", json={"email": DOCTOR_EMAIL, "password": "wrong"}
        )
        assert response.status_code == 401

    async def test_unknown_email_returns_401_not_500(self, client) -> None:  # type: ignore[no-untyped-def]
        """Несуществующий адрес — это 401, а не 500.

        Регрессия: фиктивный хеш был синтаксически невалиден, и попадание
        в эту ветку бросало ошибку argon2 → 500.
        """
        response = await client.post(
            "/auth/login", json={"email": "nobody@nowhere.demo", "password": "whatever"}
        )
        assert response.status_code == 401

    async def test_unknown_email_and_wrong_password_are_indistinguishable(
        self,
        client,  # type: ignore[no-untyped-def]
    ) -> None:
        """Ответ не должен раскрывать, зарегистрирован ли адрес."""
        unknown = await client.post(
            "/auth/login", json={"email": "nobody@nowhere.demo", "password": "x"}
        )
        wrong = await client.post(
            "/auth/login", json={"email": DOCTOR_EMAIL, "password": "wrong"}
        )
        assert unknown.status_code == wrong.status_code == 401
        assert unknown.json() == wrong.json()


class TestTimingDefence:
    async def test_password_is_verified_even_for_unknown_email(
        self,
        client,  # type: ignore[no-untyped-def]
        monkeypatch,
    ) -> None:
        """Суть защиты: argon2-сравнение выполняется и когда адреса нет.

        Проверяем факт вызова, а не время: замер времени флакует на CI,
        а инвариант «verify_password вызван в обеих ветках» — устойчив.
        """
        calls: list[str] = []

        def spy(plain: str, hashed: str) -> bool:
            calls.append(hashed)
            return verify_password(plain, hashed)

        monkeypatch.setattr(auth_module, "verify_password", spy)

        await client.post(
            "/auth/login", json={"email": "nobody@nowhere.demo", "password": "x"}
        )
        assert calls, "verify_password не вызван для несуществующего адреса"
        assert calls[0] == DUMMY_HASH, "для несуществующего адреса не использован фиктивный хеш"


class TestVerifyPassword:
    def test_dummy_hash_never_matches(self) -> None:
        assert verify_password("anything", DUMMY_HASH) is False

    def test_broken_hash_returns_false_not_raises(self) -> None:
        # Испорченный хеш не должен ронять запрос 500-й ошибкой.
        assert verify_password("anything", "not-a-valid-argon2-hash") is False

    def test_correct_password_matches(self) -> None:
        from app.infra.security import hash_password

        hashed = hash_password("secret")
        assert verify_password("secret", hashed) is True
        assert verify_password("wrong", hashed) is False
