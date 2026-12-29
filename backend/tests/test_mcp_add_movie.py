import asyncio
from contextlib import contextmanager
from unittest.mock import Mock, patch

import pytest
from mcp.server.mcpserver.exceptions import ToolError

from src.infra.mcp_server import add_movie

EMAIL_CLAIM = "https://movieproject/email"


def _seed_external_movie(
    fake_repos,
    title: str = "Argo",
    year: int | None = 2012,
) -> None:
    fake_repos.external_api.movies[(title.strip().lower(), year)] = {
        "Title": title,
        "Director": "Ben Affleck",
        "Year": "2012",
        "Runtime": "N/A",
        "Plot": "N/A",
        "Poster": "N/A",
        "Genre": "Drama, Thriller",
    }


@contextmanager
def patched_repos(fake_repos, access_token):
    with (
        patch("src.infra.mcp_server.get_access_token", return_value=access_token),
        patch(
            "src.infra.mcp_server.get_movie_repo",
            return_value=fake_repos.movies,
        ),
        patch(
            "src.infra.mcp_server.get_user_repo",
            return_value=fake_repos.users,
        ),
        patch(
            "src.infra.mcp_server.get_watch_event_repo",
            return_value=fake_repos.watch_events,
        ),
        patch(
            "src.infra.mcp_server.get_external_api_movie_repo",
            return_value=fake_repos.external_api,
        ),
    ):
        yield


class TestAddMovieTool:
    def _access_token(
        self,
        email: str = "tester@example.com",
        scopes: list[str] | None = None,
        claims: dict | None = None,
    ) -> Mock:
        token_scopes = ["movies:write"] if scopes is None else scopes
        token_claims = claims if claims is not None else {EMAIL_CLAIM: email}
        return Mock(claims=token_claims, scopes=token_scopes)

    def test_adds_movie_with_year(self, fake_repos) -> None:
        fake_repos.make_user(user_id=1)
        _seed_external_movie(fake_repos, title="Argo", year=2012)

        with patched_repos(fake_repos, self._access_token()):
            result = asyncio.run(add_movie("Argo", 2012))

        assert result == "Se agregó 'Argo' (2012)."
        assert len(fake_repos.movies.movies) == 1
        movie = fake_repos.movies.movies[0]
        assert movie.title == "Argo"
        assert movie.director == "Ben Affleck"
        assert movie.year == 2012
        assert movie.runtime is None
        assert movie.plot is None
        assert movie.poster_url is None
        assert movie.genre == "Drama, Thriller"
        assert fake_repos.watch_events.watch_events == []

    def test_adds_movie_without_year(self, fake_repos) -> None:
        fake_repos.make_user(user_id=1)
        _seed_external_movie(fake_repos, title="Argo", year=None)

        with patched_repos(fake_repos, self._access_token()):
            result = asyncio.run(add_movie("Argo"))

        assert result == "Se agregó 'Argo' (2012)."
        assert len(fake_repos.movies.movies) == 1
        assert fake_repos.movies.movies[0].title == "Argo"

    def test_strips_title_before_creating(self, fake_repos) -> None:
        fake_repos.make_user(user_id=1)
        _seed_external_movie(fake_repos, title="Argo", year=2012)

        with patched_repos(fake_repos, self._access_token()):
            result = asyncio.run(add_movie("  Argo  ", 2012))

        assert result == "Se agregó 'Argo' (2012)."
        assert fake_repos.movies.movies[0].title == "Argo"

    def test_rejects_duplicate_title(self, fake_repos) -> None:
        fake_repos.make_user(user_id=1)
        fake_repos.make_movie(movie_id=1, title="Argo")

        with patched_repos(fake_repos, self._access_token()):
            result = asyncio.run(add_movie(" argo ", 2012))

        assert result == "La película 'argo' ya está registrada."
        assert len(fake_repos.movies.movies) == 1
        assert fake_repos.watch_events.watch_events == []

    def test_returns_message_when_omdb_does_not_find_the_movie(
        self, fake_repos
    ) -> None:
        fake_repos.make_user(user_id=1)

        with patched_repos(fake_repos, self._access_token()):
            result = asyncio.run(add_movie("Inexistente", 2000))

        assert result == "No se encontraron datos sobre la película 'Inexistente'."
        assert fake_repos.movies.movies == []

    def test_rejects_blank_title(self) -> None:
        with pytest.raises(ToolError):
            asyncio.run(add_movie("   "))

    def test_rejects_when_the_user_lacks_the_write_scope(self, fake_repos) -> None:
        fake_repos.make_user(user_id=1)
        _seed_external_movie(fake_repos)
        token = self._access_token(scopes=["movies:read"])

        with patched_repos(fake_repos, token):
            with pytest.raises(ToolError) as exc_info:
                asyncio.run(add_movie("Argo", 2012))

        assert "movies:write" in str(exc_info.value)
        assert fake_repos.movies.movies == []

    def test_rejects_when_there_is_no_access_token(self) -> None:
        with patch("src.infra.mcp_server.get_access_token", return_value=None):
            with pytest.raises(ToolError):
                asyncio.run(add_movie("Argo"))

    def test_rejects_when_the_email_claim_is_missing(self, fake_repos) -> None:
        token = self._access_token(claims={})

        with patch("src.infra.mcp_server.get_access_token", return_value=token):
            with pytest.raises(ToolError):
                asyncio.run(add_movie("Argo"))

    def test_rejects_when_the_user_is_not_in_the_sheet(self, fake_repos) -> None:
        token = self._access_token(email="missing@example.com")

        with (
            patch("src.infra.mcp_server.get_access_token", return_value=token),
            patch(
                "src.infra.mcp_server.get_user_repo",
                return_value=fake_repos.users,
            ),
        ):
            with pytest.raises(ToolError):
                asyncio.run(add_movie("Argo"))
