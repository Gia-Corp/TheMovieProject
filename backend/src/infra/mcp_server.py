import logging
import re
from typing import Optional

from mcp.server.auth.middleware.auth_context import get_access_token
from mcp.server.auth.provider import AccessToken
from mcp.server.auth.settings import AuthSettings
from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError

import src.settings as settings
from src.application.auth import ExternalTokenVerifier
from src.application.dtos import (
    CreateMovieDTO,
    MovieWatchedErrorDTO,
    MovieWatchedItemDTO,
    UpdateMovieDTO,
)
from src.application.services import MovieService, UserService
from src.dependencies import (
    get_external_api_movie_repo,
    get_external_token_verifier,
    get_movie_repo,
    get_user_repo,
    get_watch_event_repo,
)

from .repos import (
    MovieAlreadyExistsError,
    MovieNotFoundError,
    UserNotFoundError,
)

logger = logging.getLogger(__name__)


def _auth_provider_config() -> tuple[ExternalTokenVerifier | None, AuthSettings | None]:
    issuer = settings.AUTH_PROVIDER_ISSUER
    resource = settings.MCP_URL

    if not issuer and not resource:
        return None, None

    if not issuer or not resource:
        logger.warning(
            "MCP auth provider disabled: "
            "AUTH_PROVIDER_DOMAIN and MCP_URL must both be set"
        )
        return None, None

    verifier = get_external_token_verifier()
    auth = AuthSettings(
        issuer_url=issuer,
        resource_server_url=resource,
        validate_token_resource=True,
        required_scopes=["movies:read", "users:read", "watch_events:read"],
        scopes_supported=[
            "movies:read",
            "movies:write",
            "users:read",
            "users:write",
            "watch_events:read",
            "watch_events:write",
        ],
    )
    return verifier, auth


_token_verifier, _auth = _auth_provider_config()

mcp = MCPServer(
    "The Movie Project",
    token_verifier=_token_verifier,
    auth=_auth,
)


def _require_scopes(access_token: AccessToken, required_scopes: list[str]) -> None:
    token_scopes = set(access_token.scopes or [])
    token_permissions = set((access_token.claims or {}).get("permissions", []) or [])
    allowed = token_scopes | token_permissions
    missing = set(required_scopes) - allowed
    if missing:
        raise ToolError(
            "No tenés permiso para realizar esta acción. "
            f"Faltan permisos: {', '.join(sorted(missing))}."
        )


@mcp.tool()
def ping() -> str:
    """Returns a fixed text to check that the MCP server works."""
    return "Pong: MCP funcionando."


@mcp.tool()
def whoami() -> str:
    """Returns the authenticated user."""
    access_token = get_access_token()
    if access_token is None:
        raise ToolError("Usuario no autorizado")

    email = (access_token.claims or {}).get(settings.AUTH_PROVIDER_EMAIL_CLAIM)
    if not email:
        raise ToolError("Usuario no autorizado")

    try:
        user = get_user_repo().get_by_email(email)
    except UserNotFoundError:
        raise ToolError("Usuario no autorizado") from None

    return user.nickname


@mcp.tool()
def search_movies_by_title(title: str) -> str:
    """Searches for movies whose title contains the given text and returns all matches."""
    if not title.strip():
        raise ToolError("El título no puede estar vacío")

    movie_service = MovieService(
        get_movie_repo(),
        get_user_repo(),
        get_watch_event_repo(),
        get_external_api_movie_repo(),
    )

    try:
        movies = movie_service.search_by_title(title)
    except MovieNotFoundError:
        return f"No se encontraron películas con el título '{title}'."

    return "\n".join(f"{movie.id} - {movie.title} ({movie.year})" for movie in movies)


@mcp.tool()
def search_movies_by_director(director: str) -> str:
    """Searches for movies whose director field contains the given text and returns all matches.

    The match is a substring match: a movie is considered to belong to the director
    if the given text is contained anywhere in the movie's director field, even when
    the field lists multiple directors separated by commas.
    """
    if not director.strip():
        raise ToolError("El director no puede estar vacío")

    movie_service = MovieService(
        get_movie_repo(),
        get_user_repo(),
        get_watch_event_repo(),
        get_external_api_movie_repo(),
    )

    try:
        movies = movie_service.search_by_director(director)
    except MovieNotFoundError:
        return f"No se encontraron películas del director '{director}'."

    return "\n".join(f"{movie.id} - {movie.title} ({movie.year})" for movie in movies)


@mcp.tool()
def has_user_watched_movie(
    title: str,
    movie_id: Optional[int] = None,
    year: Optional[int] = None,
) -> str:
    """Tells whether the authenticated user has already watched a movie given by its title.

    When the title matches several movies, an exact title match takes priority. If there is
    still ambiguity, pass movie_id or year to disambiguate.
    """
    if not title.strip():
        raise ToolError("El título no puede estar vacío")

    access_token = get_access_token()
    if access_token is None:
        raise ToolError("Usuario no autorizado")

    email = (access_token.claims or {}).get(settings.AUTH_PROVIDER_EMAIL_CLAIM)
    if not email:
        raise ToolError("Usuario no autorizado")

    try:
        user = get_user_repo().get_by_email(email)
    except UserNotFoundError:
        raise ToolError("Usuario no autorizado") from None

    movie_service = MovieService(
        get_movie_repo(),
        get_user_repo(),
        get_watch_event_repo(),
        get_external_api_movie_repo(),
    )
    result = movie_service.has_user_watched_movie(title, user.id, movie_id, year)

    if result["status"] == "not_found":
        return f"No se encontró ninguna película con el título '{title}'."

    if result["status"] == "ambiguous":
        matches = "\n".join(
            f"{movie.id} - {movie.title} ({movie.year})" for movie in result["movies"]
        )
        return (
            f"Encontré varias películas con el título '{title}':\n"
            f"{matches}\n"
            "Especificá cuál querés consultar por id o año."
        )

    movie = result["movie"]
    if result["status"] == "watched":
        watched_at = result.get("watched_at")
        date_text = f" el {watched_at:%d/%m/%Y}" if watched_at else ""
        return f"Sí, la viste: '{movie.title}' ({movie.year}){date_text}."

    return f"No, todavía no viste '{movie.title}' ({movie.year})."


@mcp.tool()
def who_watched_movie(
    title: str,
    movie_id: Optional[int] = None,
    year: Optional[int] = None,
) -> str:
    """Returns the users who have already watched a movie given by its title.

    When the title matches several movies, an exact title match takes priority. If there is
    still ambiguity, pass movie_id or year to disambiguate.
    """
    if not title.strip():
        raise ToolError("El título no puede estar vacío")

    movie_service = MovieService(
        get_movie_repo(),
        get_user_repo(),
        get_watch_event_repo(),
        get_external_api_movie_repo(),
    )
    result = movie_service.who_watched_movie(title, movie_id, year)

    if result["status"] == "not_found":
        return f"No se encontró ninguna película con el título '{title}'."

    if result["status"] == "ambiguous":
        matches = "\n".join(
            f"{movie.id} - {movie.title} ({movie.year})" for movie in result["movies"]
        )
        return (
            f"Encontré varias películas con el título '{title}':\n"
            f"{matches}\n"
            "Especificá cuál querés consultar por id o año."
        )

    movie = result["movie"]
    users = result["users"]
    if not users:
        return f"Nadie vio todavía '{movie.title}' ({movie.year})."

    nicknames = "\n".join(f"- {user.nickname}" for user in users)
    return f"Usuarios que vieron '{movie.title}' ({movie.year}):\n{nicknames}"


@mcp.tool()
def about_movie(
    title: str,
    movie_id: Optional[int] = None,
    year: Optional[int] = None,
) -> str:
    """Tells what a movie is about given its title.

    When the title matches several movies, an exact title match takes priority. If there is
    still ambiguity, pass movie_id or year to disambiguate.
    """
    if not title.strip():
        raise ToolError("El título no puede estar vacío")

    movie_service = MovieService(
        get_movie_repo(),
        get_user_repo(),
        get_watch_event_repo(),
        get_external_api_movie_repo(),
    )
    result = movie_service.about_movie(title, movie_id, year)

    if result["status"] == "not_found":
        return f"No se encontró ninguna película con el título '{title}'."

    if result["status"] == "ambiguous":
        matches = "\n".join(
            f"{movie.id} - {movie.title} ({movie.year})" for movie in result["movies"]
        )
        return (
            f"Encontré varias películas con el título '{title}':\n"
            f"{matches}\n"
            "Especificá cuál querés consultar por id o año."
        )

    movie = result["movie"]
    lines = [f"Sinopsis de '{movie.title}' ({movie.year}): {movie.plot}"]
    if movie.director:
        lines.append(f"Director: {movie.director}")
    if movie.runtime:
        lines.append(f"Duración: {movie.runtime}")
    if movie.genre:
        lines.append(f"Género: {movie.genre}")
    if movie.imdb_rating:
        lines.append(f"IMDB: {movie.imdb_rating}")
    if movie.rotten_tomatoes_rating:
        lines.append(f"Rotten Tomatoes: {movie.rotten_tomatoes_rating}")
    if movie.metacritic_rating:
        lines.append(f"Metacritic: {movie.metacritic_rating}")
    return "\n".join(lines)


@mcp.tool()
def my_watched_movies_progress() -> str:
    """Returns how many movies the authenticated user has watched out of the total, including the percentage."""
    access_token = get_access_token()
    if access_token is None:
        raise ToolError("Usuario no autorizado")

    email = (access_token.claims or {}).get(settings.AUTH_PROVIDER_EMAIL_CLAIM)
    if not email:
        raise ToolError("Usuario no autorizado")

    user_repo = get_user_repo()
    try:
        user = user_repo.get_by_email(email)
    except UserNotFoundError:
        raise ToolError("Usuario no autorizado") from None

    user_service = UserService(
        user_repo,
        get_movie_repo(),
        get_watch_event_repo(),
    )
    watch_events, movies_by_id = user_service.get_my_watched_movies(user.id)

    total = len(movies_by_id)
    if total == 0:
        return "No hay películas registradas todavía."

    watched = len([event for event in watch_events if event.movie_id in movies_by_id])
    percentage = round((watched / total) * 100, 2)
    return f"Viste {watched} de {total} películas ({percentage} %)."


@mcp.tool()
def my_recently_watched_movies(limit: int = 5) -> str:
    """Returns the authenticated user's most recently watched movies.

    Defaults to the 5 most recent. Results are ordered from most recently
    watched to least recently watched.
    """
    access_token = get_access_token()
    if access_token is None:
        raise ToolError("Usuario no autorizado")

    email = (access_token.claims or {}).get(settings.AUTH_PROVIDER_EMAIL_CLAIM)
    if not email:
        raise ToolError("Usuario no autorizado")

    user_repo = get_user_repo()
    try:
        user = user_repo.get_by_email(email)
    except UserNotFoundError:
        raise ToolError("Usuario no autorizado") from None

    user_service = UserService(
        user_repo,
        get_movie_repo(),
        get_watch_event_repo(),
    )
    watch_events, movies_by_id = user_service.get_my_watched_movies(user.id)

    watched_movies = [event for event in watch_events if event.movie_id in movies_by_id]

    if not watched_movies:
        return "No viste ninguna película todavía."

    if limit is None or limit < 1:
        limit = 5

    recent = watched_movies[:limit]

    lines = [
        f"{index}. {movies_by_id[event.movie_id].title} "
        f"({movies_by_id[event.movie_id].year}) - "
        f"vista el {event.watched_at:%d/%m/%Y}"
        for index, event in enumerate(recent, start=1)
    ]

    count_text = (
        "Tu última película vista"
        if len(recent) == 1
        else "Tus últimas películas vistas"
    )
    return f"{count_text}:\n" + "\n".join(lines)


@mcp.tool()
def mark_movies_watched(titles: list[str], watched: bool = True) -> str:
    """Marks one or more movies as watched or unwatched for the authenticated user.

    Receives a list of movie titles. When `watched` is true (default), marks them
    as watched; when false, marks them as unwatched. Titles are resolved with the
    same logic used elsewhere: an exact match (case-insensitive, trimmed) is
    preferred over a substring match. If at least one movie is marked or unmarked
    successfully, the response is successful and includes a "Fallos" section
    listing the ones that could not be processed.
    """
    if not titles:
        raise ToolError("Debés enviar al menos una película.")

    access_token = get_access_token()
    if access_token is None:
        raise ToolError("Usuario no autorizado")

    _require_scopes(access_token, ["watch_events:write"])

    email = (access_token.claims or {}).get(settings.AUTH_PROVIDER_EMAIL_CLAIM)
    if not email:
        raise ToolError("Usuario no autorizado")

    user_repo = get_user_repo()
    try:
        user = user_repo.get_by_email(email)
    except UserNotFoundError:
        raise ToolError("Usuario no autorizado") from None

    input_errors: list[MovieWatchedErrorDTO] = []
    item_dtos: list[MovieWatchedItemDTO] = []

    for index, title in enumerate(titles):
        if not isinstance(title, str) or not title.strip():
            input_errors.append(
                MovieWatchedErrorDTO(
                    title=str(title) if title is not None else f"ítem {index + 1}",
                    watched=watched,
                    error="titulo_requerido: el título es obligatorio",
                )
            )
            continue

        item_dtos.append(
            MovieWatchedItemDTO(
                title=title.strip(),
                watched=watched,
            )
        )

    user_service = UserService(
        user_repo,
        get_movie_repo(),
        get_watch_event_repo(),
    )
    # MIN = 2 CALLS, MAX = 6 CALLS
    valid_items, service_errors, _ = user_service.update_my_watched_movies(
        user.id, item_dtos
    )

    errors = input_errors + service_errors

    lines: list[str] = []
    if valid_items:
        lines.append("Películas actualizadas con éxito:")
        for item, movie in valid_items:
            estado = "marcada como vista" if item.watched else "desmarcada como vista"
            lines.append(f"- '{movie.title}' ({movie.year}): {estado}.")
    else:
        lines.append("No se pudo actualizar ninguna película.")

    if errors:
        lines.append("")
        lines.append("Fallos:")
        for error in errors:
            lines.append(f"- '{error.title}': {error.error}.")

    return "\n".join(lines)


@mcp.tool()
async def add_movie(title: str, year: Optional[int] = None) -> str:
    """Adds a movie to the catalog given its title.

    The movie data is completed from OMDb. The optional year refines the OMDb
    lookup. If a movie with the same title already exists, the request is rejected.
    """
    if not title.strip():
        raise ToolError("El título no puede estar vacío")

    access_token = get_access_token()
    if access_token is None:
        raise ToolError("Usuario no autorizado")

    _require_scopes(access_token, ["movies:write"])

    email = (access_token.claims or {}).get(settings.AUTH_PROVIDER_EMAIL_CLAIM)
    if not email:
        raise ToolError("Usuario no autorizado")

    try:
        get_user_repo().get_by_email(email)
    except UserNotFoundError:
        raise ToolError("Usuario no autorizado") from None

    movie_service = MovieService(
        get_movie_repo(),
        get_user_repo(),
        get_watch_event_repo(),
        get_external_api_movie_repo(),
    )

    clean_title = title.strip()
    try:
        movie = await movie_service.create_movie(
            CreateMovieDTO(title=clean_title, year=year)
        )
    except MovieAlreadyExistsError:
        return f"La película '{clean_title}' ya está registrada."
    except MovieNotFoundError:
        return f"No se encontraron datos sobre la película '{clean_title}'."

    return f"Se agregó '{movie.title}' ({movie.year})."


@mcp.tool()
def recommend_movies_by_genre(genre: str, limit: int = 5) -> str:
    """Recommends random unwatched movies of the given genre to the authenticated user.

    Defaults to 5 movies. All recommendations are chosen randomly among the movies
    of that genre that the authenticated user has not watched yet.
    """
    if not genre.strip():
        raise ToolError("El género no puede estar vacío")

    access_token = get_access_token()
    if access_token is None:
        raise ToolError("Usuario no autorizado")

    email = (access_token.claims or {}).get(settings.AUTH_PROVIDER_EMAIL_CLAIM)
    if not email:
        raise ToolError("Usuario no autorizado")

    user_repo = get_user_repo()
    try:
        user = user_repo.get_by_email(email)
    except UserNotFoundError:
        raise ToolError("Usuario no autorizado") from None

    if limit is None or limit < 1:
        limit = 5

    movie_service = MovieService(
        get_movie_repo(),
        user_repo,
        get_watch_event_repo(),
        get_external_api_movie_repo(),
    )

    try:
        movies = movie_service.recommend_movies_by_genre(genre, user.id, limit)
    except MovieNotFoundError:
        return f"No se encontraron películas del género '{genre}'."

    if not movies:
        return f"Ya viste todas las películas del género '{genre}'."

    lines = [
        f"{index}. {movie.title} ({movie.year})"
        for index, movie in enumerate(movies, start=1)
    ]
    count_text = (
        "Película recomendada" if len(movies) == 1 else "Películas recomendadas"
    )
    return f"{count_text} del género '{genre}':\n" + "\n".join(lines)


def _normalize_runtime(value: str) -> Optional[str]:
    clean = value.strip()
    if not clean:
        raise ToolError("La duración no puede estar vacía")
    if clean.lower() == "n/a":
        return None
    match = re.fullmatch(r"(\d+)(?:\s+min)?", clean, re.IGNORECASE)
    if not match:
        raise ToolError(
            "La duración debe ser un número de minutos o tener el formato 'X min'."
        )
    return f"{match.group(1)} min"


@mcp.tool()
def edit_movie(
    title: str,
    movie_id: Optional[int] = None,
    year: Optional[int] = None,
    new_title: Optional[str] = None,
    director: Optional[str] = None,
    new_year: Optional[int] = None,
    runtime: Optional[str] = None,
    plot: Optional[str] = None,
    poster_url: Optional[str] = None,
    genre: Optional[str] = None,
) -> str:
    """Edits the fields of a movie identified by its title.

    The editable fields are the same as in the REST API: title, director, year,
    runtime, plot, poster_url and genre. Use new_title to change the title and
    new_year to change the year, since title and year identify the movie.
    The runtime accepts a number of minutes or "X min" and is always stored as
    "X min"; "N/A" clears it. When the title matches several movies, an exact
    title match takes priority. If there is still ambiguity, pass movie_id or
    year to disambiguate.
    """
    if not title.strip():
        raise ToolError("El título no puede estar vacío")

    access_token = get_access_token()
    if access_token is None:
        raise ToolError("Usuario no autorizado")

    _require_scopes(access_token, ["movies:write"])

    email = (access_token.claims or {}).get(settings.AUTH_PROVIDER_EMAIL_CLAIM)
    if not email:
        raise ToolError("Usuario no autorizado")

    try:
        get_user_repo().get_by_email(email)
    except UserNotFoundError:
        raise ToolError("Usuario no autorizado") from None

    changes: dict[str, object] = {}
    if new_title is not None:
        if not new_title.strip():
            raise ToolError("El título nuevo no puede estar vacío")
        changes["title"] = new_title.strip()
    if director is not None:
        if not director.strip():
            raise ToolError("El director no puede estar vacío")
        changes["director"] = director.strip()
    if new_year is not None:
        if new_year < 0:
            raise ToolError("El año no puede ser negativo")
        changes["year"] = new_year
    if runtime is not None:
        changes["runtime"] = _normalize_runtime(runtime)
    if plot is not None:
        if not plot.strip():
            raise ToolError("La sinopsis no puede estar vacía")
        changes["plot"] = plot.strip()
    if poster_url is not None:
        if not poster_url.strip():
            raise ToolError("La URL del póster no puede estar vacía")
        changes["poster_url"] = poster_url.strip()
    if genre is not None:
        if not genre.strip():
            raise ToolError("El género no puede estar vacío")
        changes["genre"] = genre.strip()

    if not changes:
        raise ToolError("Debés enviar al menos un campo para editar.")

    movie_service = MovieService(
        get_movie_repo(),
        get_user_repo(),
        get_watch_event_repo(),
        get_external_api_movie_repo(),
    )
    result = movie_service._resolve_movie(title, movie_id, year)

    if result["status"] == "not_found":
        return f"No se encontró ninguna película con el título '{title}'."

    if result["status"] == "ambiguous":
        matches = "\n".join(
            f"{movie.id} - {movie.title} ({movie.year})" for movie in result["movies"]
        )
        return (
            f"Encontré varias películas con el título '{title}':\n"
            f"{matches}\n"
            "Especificá cuál querés editar por id o año."
        )

    movie = result["movie"]
    original_title = movie.title
    original_year = movie.year
    movie_service.update_movie(movie.id, UpdateMovieDTO(**changes))

    lines = [f"Se editó '{original_title}' ({original_year}):"]
    for field, value in changes.items():
        display_value = value if value is not None else "(sin valor)"
        lines.append(f"- {field}: {display_value}")
    return "\n".join(lines)
