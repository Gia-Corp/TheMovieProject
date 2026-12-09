import bcrypt
from typing import Optional

from fastapi import HTTPException
from fastapi.security import OAuth2PasswordRequestForm

from src.application.auth import TokenProvider
from src.application.repos import UserRepository
from src.domain import User


class AuthService:
    def __init__(self, user_repo: UserRepository, token_provider: TokenProvider):
        self._user_repo = user_repo
        self._token_provider = token_provider

    def verify_password(self, plain_password: str, hashed_password: str) -> bool:
        return bcrypt.checkpw(
            plain_password.encode("utf-8"), hashed_password.encode("utf-8")
        )

    def login(self, form_data: OAuth2PasswordRequestForm) -> tuple[User, str, str]:
        user = self._user_repo.get_by_email(form_data.username)

        if not self.verify_password(form_data.password, user.hashed_password):
            raise HTTPException(status_code=401, detail="Credenciales incorrectas")

        access_token = self._token_provider.create_access_token(
            {"sub": str(user.id), "role": user.role}
        )
        refresh_token = self._token_provider.create_refresh_token(
            {"sub": str(user.id), "role": user.role}
        )

        return user, access_token, refresh_token

    def refresh(self, refresh_token: Optional[str]) -> tuple[User, str]:
        if not refresh_token:
            raise HTTPException(status_code=401)

        payload = self._token_provider.verify_token(refresh_token, "refresh")
        if not payload:
            raise HTTPException(
                status_code=401, detail="Refresh token inválido o expirado"
            )

        new_access_token = self._token_provider.create_access_token(
            {"sub": payload["sub"], "role": payload["role"]}
        )

        user = self._user_repo.get_by_id(int(payload["sub"]))

        return user, new_access_token
