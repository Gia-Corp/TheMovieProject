from contextlib import contextmanager
from unittest.mock import Mock, patch

import pytest
from mcp.server.mcpserver.exceptions import ToolError

from src.infra.mcp_server import recommend_movies_by_genre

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
        patch(
            "src.infra.mcp_server.get_external_api_movie_repo",
            return_value=fake_repos.external_api,
        ),
    ):
        yield


def deterministic_sample(population, k):
    return population[:k]


class TestRecommendMoviesByGenreTool:
    def _access_token(self, email: str = "tester@example.com") -> Mock:
        return Mock(claims={EMAIL_CLAIM: email})

    def test_returns_up_to_5_unwatched_movies_of_the_genre(self, fake_repos) -> None:
        fake_repos.make_user(user_id=1)
        for movie_id in range(1, 8):
            fake_repos.make_movie(
                movie_id=movie_id,
                title=f"Movie {movie_id}",
                year=2000 + movie_id,
                genre="Action",
            )

        with (
            patched_repos(fake_repos, self._access_token()),
            patch(
                "src.application.services.movie_service.random.sample",
                side_effect=deterministic_sample,
            ),
        ):
            result = recommend_movies_by_genre("Action")

        assert "Películas recomendadas del género 'Action':" in result
        assert "1. Movie 1 (2001)" in result
        assert "5. Movie 5 (2005)" in result
        assert "Movie 6" not in result

    def test_excludes_watched_movies_of_the_genre(self, fake_repos) -> None:
        fake_repos.make_user(user_id=1)
        fake_repos.make_movie(movie_id=1, title="Watched", genre="Action")
        fake_repos.make_movie(movie_id=2, title="Unwatched A", genre="Action")
        fake_repos.make_movie(movie_id=3, title="Unwatched B", genre="Action")
        fake_repos.make_watch_event(movie_id=1, user_id=1)

        with (
            patched_repos(fake_repos, self._access_token()),
            patch(
                "src.application.services.movie_service.random.sample",
                side_effect=deterministic_sample,
            ),
        ):
            result = recommend_movies_by_genre("Action")

        assert "Watched" not in result
        assert "1. Unwatched A" in result
        assert "2. Unwatched B" in result

    def test_only_considers_movies_of_the_given_genre(self, fake_repos) -> None:
        fake_repos.make_user(user_id=1)
        fake_repos.make_movie(movie_id=1, title="Action Movie", genre="Action")
        fake_repos.make_movie(movie_id=2, title="Drama Movie", genre="Drama")

        with (
            patched_repos(fake_repos, self._access_token()),
            patch(
                "src.application.services.movie_service.random.sample",
                side_effect=deterministic_sample,
            ),
        ):
            result = recommend_movies_by_genre("Action")

        assert "Action Movie" in result
        assert "Drama Movie" not in result

    def test_respects_the_given_limit(self, fake_repos) -> None:
        fake_repos.make_user(user_id=1)
        for movie_id in range(1, 6):
            fake_repos.make_movie(
                movie_id=movie_id,
                title=f"Movie {movie_id}",
                genre="Action",
            )

        with (
            patched_repos(fake_repos, self._access_token()),
            patch(
                "src.application.services.movie_service.random.sample",
                side_effect=deterministic_sample,
            ),
        ):
            result = recommend_movies_by_genre("Action", limit=2)

        assert "1. Movie 1" in result
        assert "2. Movie 2" in result
        assert "Movie 3" not in result

    def test_defaults_limit_to_5_when_invalid(self, fake_repos) -> None:
        fake_repos.make_user(user_id=1)
        for movie_id in range(1, 8):
            fake_repos.make_movie(
                movie_id=movie_id,
                title=f"Movie {movie_id}",
                genre="Action",
            )

        with (
            patched_repos(fake_repos, self._access_token()),
            patch(
                "src.application.services.movie_service.random.sample",
                side_effect=deterministic_sample,
            ),
        ):
            result = recommend_movies_by_genre("Action", limit=0)

        assert "5. Movie 5" in result
        assert "Movie 6" not in result

    def test_returns_message_when_all_genre_movies_are_watched(
        self, fake_repos
    ) -> None:
        fake_repos.make_user(user_id=1)
        fake_repos.make_movie(movie_id=1, genre="Action")
        fake_repos.make_movie(movie_id=2, genre="Action")
        fake_repos.make_watch_event(movie_id=1, user_id=1)
        fake_repos.make_watch_event(movie_id=2, user_id=1)

        with patched_repos(fake_repos, self._access_token()):
            result = recommend_movies_by_genre("Action")

        assert result == "Ya viste todas las películas del género 'Action'."

    def test_returns_message_when_there_are_no_movies_of_the_genre(
        self, fake_repos
    ) -> None:
        fake_repos.make_user(user_id=1)
        fake_repos.make_movie(movie_id=1, genre="Drama")

        with patched_repos(fake_repos, self._access_token()):
            result = recommend_movies_by_genre("Action")

        assert result == "No se encontraron películas del género 'Action'."

    def test_rejects_blank_genre(self) -> None:
        with pytest.raises(ToolError):
            recommend_movies_by_genre("   ")

    def test_rejects_when_there_is_no_access_token(self) -> None:
        with patch("src.infra.mcp_server.get_access_token", return_value=None):
            with pytest.raises(ToolError):
                recommend_movies_by_genre("Action")

    def test_rejects_when_the_email_claim_is_missing(self) -> None:
        access_token = Mock(claims={})

        with patch("src.infra.mcp_server.get_access_token", return_value=access_token):
            with pytest.raises(ToolError):
                recommend_movies_by_genre("Action")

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
                recommend_movies_by_genre("Action")
