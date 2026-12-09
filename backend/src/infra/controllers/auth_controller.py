from fastapi import APIRouter, Depends, Response, Cookie
from fastapi.security import OAuth2PasswordRequestForm
from src.application.services import AuthService
from src.dependencies import get_auth_service
from src.application.dtos import AuthResponseDTO


auth_controller = APIRouter(
    prefix="/auth",
    tags=["Auth"],
)


@auth_controller.post("/login", response_model=AuthResponseDTO)
async def login(
    response: Response,
    form_data: OAuth2PasswordRequestForm = Depends(),
    auth_service: AuthService = Depends(get_auth_service),
):
    user, access_token, refresh_token = auth_service.login(form_data)

    # Refresh token en cookie HttpOnly
    response.set_cookie(
        key="refresh_token",
        value=refresh_token,
        httponly=True,
        secure=True,
        samesite="lax",
        max_age=60 * 60 * 24 * 7,
    )

    return {"access_token": access_token, "token_type": "bearer", "user": user}


@auth_controller.post("/refresh", response_model=AuthResponseDTO)
async def refresh(
    refresh_token: str = Cookie(None),
    auth_service: AuthService = Depends(get_auth_service),
):
    user, new_access_token = auth_service.refresh(refresh_token)

    return {"access_token": new_access_token, "token_type": "bearer", "user": user}


@auth_controller.post("/logout")
async def logout(response: Response):
    response.delete_cookie("refresh_token")
    return {"message": "Sesión cerrada"}
