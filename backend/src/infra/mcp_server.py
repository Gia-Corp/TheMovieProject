import logging

from mcp.server.auth.middleware.auth_context import get_access_token
from mcp.server.auth.settings import AuthSettings
from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError

import src.settings as settings
from src.application.services import MovieService
from src.dependencies import (
    get_external_api_movie_repo,
    get_external_token_verifier,
    get_movie_repo,
    get_user_repo,
    get_watch_event_repo,
)

from .auth import Auth0TokenVerifier
from .repos import MovieNotFoundError, UserNotFoundError

logger = logging.getLogger(__name__)


def _auth0_config() -> tuple[Auth0TokenVerifier | None, AuthSettings | None]:
    issuer = settings.AUTH0_ISSUER
    resource = settings.MCP_URL

    if not issuer and not resource:
        return None, None

    if not issuer or not resource:
        logger.warning("MCP Auth0 disabled: AUTH0_DOMAIN and MCP_URL must both be set")
        return None, None

    verifier = get_external_token_verifier()
    auth = AuthSettings(
        issuer_url=issuer,
        resource_server_url=resource,
        validate_token_resource=True,
    )
    return verifier, auth


_token_verifier, _auth = _auth0_config()

mcp = MCPServer(
    "The Movie Project",
    token_verifier=_token_verifier,
    auth=_auth,
)


@mcp.tool()
def ping() -> str:
    """Responde con un texto fijo para probar que el MCP funciona."""
    return "Pong: MCP funcionando."


@mcp.tool()
def whoami() -> str:
    """Devuelve el usuario autenticado."""
    access_token = get_access_token()
    if access_token is None:
        raise ToolError("Usuario no autorizado")

    email = (access_token.claims or {}).get(settings.AUTH0_EMAIL_CLAIM)
    if not email:
        raise ToolError("Usuario no autorizado")

    try:
        user = get_user_repo().get_by_email(email)
    except UserNotFoundError:
        raise ToolError("Usuario no autorizado") from None

    return user.nickname


@mcp.tool()
def buscar_peliculas_por_titulo(titulo: str) -> str:
    """Busca películas cuyo título contenga el texto dado y devuelve todas las coincidencias."""
    if not titulo.strip():
        raise ToolError("El título no puede estar vacío")

    movie_service = MovieService(
        get_movie_repo(),
        get_user_repo(),
        get_watch_event_repo(),
        get_external_api_movie_repo(),
    )

    try:
        movies = movie_service.search_by_title(titulo)
    except MovieNotFoundError:
        return f"No se encontraron películas con el título '{titulo}'."

    return "\n".join(f"{movie.id} - {movie.title} ({movie.year})" for movie in movies)
