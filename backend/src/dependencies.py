from functools import lru_cache

import gspread
import src.settings as settings
from .infra import (
    Auth0TokenVerifier,
    GoogleSheetsMovieRepository,
    OMDBMovieRepository,
    GoogleSheetsUserRepository,
    GoogleSheetsWatchEventRepository,
    JWTProvider,
)
from .application.auth import ExternalTokenVerifier, TokenProvider
from .application.repos import (
    ExternalMovieRepository,
    MovieRepository,
    UserRepository,
    WatchEventRepository,
)
from .application.services import (
    AuthService,
    MovieService,
    UserService,
    WatchEventService,
)
from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer


@lru_cache
def _get_spreadsheet():
    client = gspread.service_account_from_dict(settings.SHEET_CREDENTIALS)
    return client.open(settings.SHEET_NAME)


@lru_cache
def get_movie_repo():
    return GoogleSheetsMovieRepository(_get_spreadsheet().get_worksheet(0))


@lru_cache
def get_external_api_movie_repo():
    return OMDBMovieRepository(settings.MOVIE_API_URL, settings.MOVIE_API_KEY)


@lru_cache
def get_user_repo():
    return GoogleSheetsUserRepository(_get_spreadsheet().get_worksheet(1))


@lru_cache
def get_watch_event_repo():
    return GoogleSheetsWatchEventRepository(_get_spreadsheet().get_worksheet(2))


@lru_cache
def get_token_provider():
    return JWTProvider(
        settings.JWT_SECRET_KEY,
        settings.JWT_ALGORITHM,
        settings.ACCESS_TOKEN_EXPIRE_MINUTES,
        settings.REFRESH_TOKEN_EXPIRE_DAYS,
    )


@lru_cache
def get_external_token_verifier() -> ExternalTokenVerifier:
    return Auth0TokenVerifier(settings.AUTH_PROVIDER_ISSUER, settings.MCP_URL)


def get_movie_service(
    movie_repo: MovieRepository = Depends(get_movie_repo),
    user_repo: UserRepository = Depends(get_user_repo),
    watch_event_repo: WatchEventRepository = Depends(get_watch_event_repo),
    external_api_movie_repo: ExternalMovieRepository = Depends(
        get_external_api_movie_repo
    ),
) -> MovieService:
    return MovieService(
        movie_repo, user_repo, watch_event_repo, external_api_movie_repo
    )


def get_user_service(
    user_repo: UserRepository = Depends(get_user_repo),
    movie_repo: MovieRepository = Depends(get_movie_repo),
    watch_event_repo: WatchEventRepository = Depends(get_watch_event_repo),
) -> UserService:
    return UserService(user_repo, movie_repo, watch_event_repo)


def get_watch_event_service(
    movie_repo: MovieRepository = Depends(get_movie_repo),
    user_repo: UserRepository = Depends(get_user_repo),
    watch_event_repo: WatchEventRepository = Depends(get_watch_event_repo),
) -> WatchEventService:
    return WatchEventService(movie_repo, user_repo, watch_event_repo)


def get_auth_service(
    user_repo: UserRepository = Depends(get_user_repo),
    token_provider: TokenProvider = Depends(get_token_provider),
) -> AuthService:
    return AuthService(user_repo, token_provider)


oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/auth/login")


async def get_current_user(
    token: str = Depends(oauth2_scheme),
    token_provider: TokenProvider = Depends(get_token_provider),
    user_repo: UserRepository = Depends(get_user_repo),
):
    payload = token_provider.verify_token(token, "access")
    if not payload:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            headers={"WWW-Authenticate": "Bearer"},
        )

    return user_repo.get_by_id(int(payload["sub"]))
