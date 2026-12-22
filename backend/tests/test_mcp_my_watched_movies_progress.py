from contextlib import contextmanager
from unittest.mock import Mock, patch

import pytest
from mcp.server.mcpserver.exceptions import ToolError

from src.infra.mcp_server import my_watched_movies_progress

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


class TestMyWatchedMoviesProgressTool:
    def _access_token(self, email: str = "tester@example.com") -> Mock:
        return Mock(claims={EMAIL_CLAIM: email})

    def test_returns_progress_with_watched_and_total_movies(self, fake_repos) -> None:
        fake_repos.make_user(user_id=1)
        fake_repos.make_movie(movie_id=1)
        fake_repos.make_movie(movie_id=2)
        fake_repos.make_movie(movie_id=3)
        fake_repos.make_movie(movie_id=4)
        fake_repos.make_watch_event(movie_id=1, user_id=1)

        with patched_repos(fake_repos, self._access_token()):
            result = my_watched_movies_progress()

        assert result == "Viste 1 de 4 películas (25.0 %)."

    def test_returns_zero_watched_when_the_user_has_no_events(self, fake_repos) -> None:
        fake_repos.make_user(user_id=1)
        fake_repos.make_movie(movie_id=1)
        fake_repos.make_movie(movie_id=2)

        with patched_repos(fake_repos, self._access_token()):
            result = my_watched_movies_progress()

        assert result == "Viste 0 de 2 películas (0.0 %)."

    def test_returns_one_hundred_percent_when_all_movies_are_watched(
        self, fake_repos
    ) -> None:
        fake_repos.make_user(user_id=1)
        fake_repos.make_movie(movie_id=1)
        fake_repos.make_movie(movie_id=2)
        fake_repos.make_watch_event(movie_id=1, user_id=1)
        fake_repos.make_watch_event(movie_id=2, user_id=1)

        with patched_repos(fake_repos, self._access_token()):
            result = my_watched_movies_progress()

        assert result == "Viste 2 de 2 películas (100.0 %)."

    def test_returns_message_when_there_are_no_movies(self, fake_repos) -> None:
        fake_repos.make_user(user_id=1)

        with patched_repos(fake_repos, self._access_token()):
            result = my_watched_movies_progress()

        assert result == "No hay películas registradas todavía."

    def test_ignores_watch_events_for_movies_not_in_the_catalog(
        self, fake_repos
    ) -> None:
        fake_repos.make_user(user_id=1)
        fake_repos.make_movie(movie_id=1)
        fake_repos.make_watch_event(movie_id=999, user_id=1)

        with patched_repos(fake_repos, self._access_token()):
            result = my_watched_movies_progress()

        assert result == "Viste 0 de 1 películas (0.0 %)."

    def test_only_counts_events_of_the_authenticated_user(self, fake_repos) -> None:
        fake_repos.make_user(user_id=1, email="tester@example.com")
        fake_repos.make_user(user_id=2, email="other@example.com")
        fake_repos.make_movie(movie_id=1)
        fake_repos.make_movie(movie_id=2)
        fake_repos.make_watch_event(movie_id=1, user_id=2)

        with patched_repos(fake_repos, self._access_token()):
            result = my_watched_movies_progress()

        assert result == "Viste 0 de 2 películas (0.0 %)."

    def test_rejects_when_there_is_no_access_token(self) -> None:
        with patch("src.infra.mcp_server.get_access_token", return_value=None):
            with pytest.raises(ToolError):
                my_watched_movies_progress()

    def test_rejects_when_the_email_claim_is_missing(self) -> None:
        access_token = Mock(claims={})

        with patch("src.infra.mcp_server.get_access_token", return_value=access_token):
            with pytest.raises(ToolError):
                my_watched_movies_progress()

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
                my_watched_movies_progress()
