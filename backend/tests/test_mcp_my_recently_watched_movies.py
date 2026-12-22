from contextlib import contextmanager
from datetime import datetime
from unittest.mock import Mock, patch

import pytest
from mcp.server.mcpserver.exceptions import ToolError

from src.domain import WatchEvent
from src.infra.mcp_server import my_recently_watched_movies

EMAIL_CLAIM = "https://movieproject/email"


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
    ):
        yield


def add_watch_event(fake_repos, movie_id: int, user_id: int, watched_at: datetime):
    event = WatchEvent(movie_id=movie_id, user_id=user_id, watched_at=watched_at)
    fake_repos.watch_events.watch_events.append(event)
    return event


class TestMyRecentlyWatchedMoviesTool:
    def _access_token(self, email: str = "tester@example.com") -> Mock:
        return Mock(claims={EMAIL_CLAIM: email})

    def test_returns_movies_ordered_from_most_recent_to_least_recent(
        self, fake_repos
    ) -> None:
        fake_repos.make_user(user_id=1)
        fake_repos.make_movie(movie_id=1, title="Argo", year=2012)
        fake_repos.make_movie(movie_id=2, title="Origen", year=2010)
        fake_repos.make_movie(movie_id=3, title="Interestelar", year=2014)
        add_watch_event(fake_repos, 2, 1, datetime(2026, 12, 20, 10, 0, 0))
        add_watch_event(fake_repos, 1, 1, datetime(2026, 12, 18, 10, 0, 0))
        add_watch_event(fake_repos, 3, 1, datetime(2026, 12, 22, 10, 0, 0))

        with patched_repos(fake_repos, self._access_token()):
            result = my_recently_watched_movies()

        assert result == (
            "Tus últimas películas vistas:\n"
            "1. Interestelar (2014) - vista el 22/12/2026\n"
            "2. Origen (2010) - vista el 20/12/2026\n"
            "3. Argo (2012) - vista el 18/12/2026"
        )

    def test_defaults_to_the_5_most_recent_movies(self, fake_repos) -> None:
        fake_repos.make_user(user_id=1)
        for movie_id in range(1, 8):
            fake_repos.make_movie(movie_id=movie_id, title=f"Pelicula {movie_id}")
            add_watch_event(
                fake_repos,
                movie_id,
                1,
                datetime(2026, 12, 1 + movie_id, 10, 0, 0),
            )

        with patched_repos(fake_repos, self._access_token()):
            result = my_recently_watched_movies()

        lines = result.splitlines()
        assert lines[0] == "Tus últimas películas vistas:"
        assert len(lines) == 6
        assert "Pelicula 7" in lines[1]
        assert "Pelicula 3" in lines[5]
        assert "Pelicula 2 (" not in result
        assert "Pelicula 1 (" not in result

    def test_respects_a_custom_limit(self, fake_repos) -> None:
        fake_repos.make_user(user_id=1)
        for movie_id in range(1, 4):
            fake_repos.make_movie(movie_id=movie_id, title=f"Pelicula {movie_id}")
            add_watch_event(
                fake_repos,
                movie_id,
                1,
                datetime(2026, 12, 1 + movie_id, 10, 0, 0),
            )

        with patched_repos(fake_repos, self._access_token()):
            result = my_recently_watched_movies(limit=2)

        assert result == (
            "Tus últimas películas vistas:\n"
            "1. Pelicula 3 (2012) - vista el 04/12/2026\n"
            "2. Pelicula 2 (2012) - vista el 03/12/2026"
        )

    def test_uses_singular_when_only_one_movie_is_watched(self, fake_repos) -> None:
        fake_repos.make_user(user_id=1)
        fake_repos.make_movie(movie_id=1, title="Argo", year=2012)
        add_watch_event(fake_repos, 1, 1, datetime(2026, 12, 22, 10, 0, 0))

        with patched_repos(fake_repos, self._access_token()):
            result = my_recently_watched_movies()

        assert result == (
            "Tu última película vista:\n1. Argo (2012) - vista el 22/12/2026"
        )

    def test_returns_message_when_the_user_has_no_watched_movies(
        self, fake_repos
    ) -> None:
        fake_repos.make_user(user_id=1)
        fake_repos.make_movie(movie_id=1)

        with patched_repos(fake_repos, self._access_token()):
            result = my_recently_watched_movies()

        assert result == "No viste ninguna película todavía."

    def test_ignores_watch_events_for_movies_not_in_the_catalog(
        self, fake_repos
    ) -> None:
        fake_repos.make_user(user_id=1)
        fake_repos.make_movie(movie_id=1, title="Argo", year=2012)
        add_watch_event(fake_repos, 999, 1, datetime(2026, 12, 22, 10, 0, 0))
        add_watch_event(fake_repos, 1, 1, datetime(2026, 12, 21, 10, 0, 0))

        with patched_repos(fake_repos, self._access_token()):
            result = my_recently_watched_movies()

        assert result == (
            "Tu última película vista:\n1. Argo (2012) - vista el 21/12/2026"
        )

    def test_only_shows_movies_of_the_authenticated_user(self, fake_repos) -> None:
        fake_repos.make_user(user_id=1, email="tester@example.com")
        fake_repos.make_user(user_id=2, email="other@example.com")
        fake_repos.make_movie(movie_id=1, title="Argo", year=2012)
        fake_repos.make_movie(movie_id=2, title="Origen", year=2010)
        add_watch_event(fake_repos, 2, 2, datetime(2026, 12, 22, 10, 0, 0))
        add_watch_event(fake_repos, 1, 1, datetime(2026, 12, 20, 10, 0, 0))

        with patched_repos(fake_repos, self._access_token()):
            result = my_recently_watched_movies()

        assert result == (
            "Tu última película vista:\n1. Argo (2012) - vista el 20/12/2026"
        )

    def test_rejects_when_there_is_no_access_token(self) -> None:
        with patch("src.infra.mcp_server.get_access_token", return_value=None):
            with pytest.raises(ToolError):
                my_recently_watched_movies()

    def test_rejects_when_the_email_claim_is_missing(self) -> None:
        access_token = Mock(claims={})

        with patch("src.infra.mcp_server.get_access_token", return_value=access_token):
            with pytest.raises(ToolError):
                my_recently_watched_movies()

    def test_rejects_when_the_user_is_not_in_the_sheet(self, fake_repos) -> None:
        with (
            patch(
                "src.infra.mcp_server.get_access_token",
                return_value=self._access_token(email="missing@example.com"),
            ),
            patch(
                "src.infra.mcp_server.get_user_repo",
                return_value=fake_repos.users,
            ),
        ):
            with pytest.raises(ToolError):
                my_recently_watched_movies()
