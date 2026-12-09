import bcrypt
from typing import Optional

from fastapi import HTTPException
from fastapi.security import OAuth2PasswordRequestForm

from src.application.auth import JWTHandler
from src.domain import User
from src.infra import GoogleSheetsUserRepository


class AuthService:
    def __init__(self, user_repo: GoogleSheetsUserRepository, jwt_handler: JWTHandler):
        self._user_repo = user_repo
        self._jwt_handler = jwt_handler

    def verify_password(self, plain_password: str, hashed_password: str) -> bool:
        return bcrypt.checkpw(
            plain_password.encode("utf-8"), hashed_password.encode("utf-8")
        )

    def login(self, form_data: OAuth2PasswordRequestForm) -> tuple[User, str, str]:
        user = self._user_repo.get_by_email(form_data.username)

        if not self.verify_password(form_data.password, user.hashed_password):
            raise HTTPException(status_code=401, detail="Credenciales incorrectas")

        access_token = self._jwt_handler.create_access_token(
            {"sub": str(user.id), "role": user.role}
        )
        refresh_token = self._jwt_handler.create_refresh_token(
            {"sub": str(user.id), "role": user.role}
        )

        return user, access_token, refresh_token

    def refresh(self, refresh_token: Optional[str]) -> tuple[User, str]:
        if not refresh_token:
            raise HTTPException(status_code=401)

        payload = self._jwt_handler.verify_token(refresh_token, "refresh")
        if not payload:
            raise HTTPException(
                status_code=401, detail="Refresh token inválido o expirado"
            )

        new_access_token = self._jwt_handler.create_access_token(
            {"sub": payload["sub"], "role": payload["role"]}
        )

        user = self._user_repo.get_by_id(int(payload["sub"]))

        return user, new_access_token
