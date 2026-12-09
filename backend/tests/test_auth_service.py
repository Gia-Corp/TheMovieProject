import bcrypt
import pytest
from fastapi import HTTPException
from fastapi.security import OAuth2PasswordRequestForm

from src.application.auth import TokenProvider
from src.application.services import AuthService
from src.infra import UserNotFoundError


def _hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")


class TestAuthService:
    def _service(self, fake_repos, jwt_provider: TokenProvider) -> AuthService:
        return AuthService(fake_repos.users, jwt_provider)

    def _form(self, username: str, password: str) -> OAuth2PasswordRequestForm:
        return OAuth2PasswordRequestForm(username=username, password=password)

    def test_login_returns_user_and_tokens(
        self, fake_repos, jwt_provider: TokenProvider
    ) -> None:
        fake_repos.make_user(
            user_id=1,
            email="tester@example.com",
            hashed_password=_hash_password("secret"),
            role="user",
        )
        service = self._service(fake_repos, jwt_provider)

        user, access_token, refresh_token = service.login(
            self._form("tester@example.com", "secret")
        )

        assert user.id == 1
        assert jwt_provider.verify_token(access_token, "access") is not None
        assert jwt_provider.verify_token(refresh_token, "refresh") is not None

    def test_login_rejects_wrong_password(
        self, fake_repos, jwt_provider: TokenProvider
    ) -> None:
        fake_repos.make_user(
            user_id=1,
            email="tester@example.com",
            hashed_password=_hash_password("secret"),
        )
        service = self._service(fake_repos, jwt_provider)

        with pytest.raises(HTTPException) as error:
            service.login(self._form("tester@example.com", "wrong"))

        assert error.value.status_code == 401
        assert error.value.detail == "Credenciales incorrectas"

    def test_login_raises_when_email_missing(
        self, fake_repos, jwt_provider: TokenProvider
    ) -> None:
        service = self._service(fake_repos, jwt_provider)

        with pytest.raises(UserNotFoundError):
            service.login(self._form("missing@example.com", "secret"))

    def test_refresh_returns_new_access_token(
        self, fake_repos, jwt_provider: TokenProvider
    ) -> None:
        fake_repos.make_user(user_id=1, role="user")
        service = self._service(fake_repos, jwt_provider)
        refresh_token = jwt_provider.create_refresh_token({"sub": "1", "role": "user"})

        user, access_token = service.refresh(refresh_token)

        assert user.id == 1
        assert jwt_provider.verify_token(access_token, "access") is not None

    def test_refresh_rejects_invalid_token(
        self, fake_repos, jwt_provider: TokenProvider
    ) -> None:
        service = self._service(fake_repos, jwt_provider)

        with pytest.raises(HTTPException) as error:
            service.refresh("not-a-valid-token")

        assert error.value.status_code == 401

    def test_refresh_rejects_access_token_used_as_refresh(
        self, fake_repos, jwt_provider: TokenProvider
    ) -> None:
        fake_repos.make_user(user_id=1, role="user")
        service = self._service(fake_repos, jwt_provider)
        access_token = jwt_provider.create_access_token({"sub": "1", "role": "user"})

        with pytest.raises(HTTPException) as error:
            service.refresh(access_token)

        assert error.value.status_code == 401

    def test_refresh_rejects_missing_token(
        self, fake_repos, jwt_provider: TokenProvider
    ) -> None:
        service = self._service(fake_repos, jwt_provider)

        with pytest.raises(HTTPException) as error:
            service.refresh(None)

        assert error.value.status_code == 401
