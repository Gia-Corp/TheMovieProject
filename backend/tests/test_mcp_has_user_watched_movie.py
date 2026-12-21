from contextlib import contextmanager
from unittest.mock import Mock, patch

import pytest
from mcp.server.mcpserver.exceptions import ToolError

from src.infra.mcp_server import has_user_watched_movie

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


class TestHasUserWatchedMovieTool:
    def _access_token(self, email: str = "tester@example.com") -> Mock:
        return Mock(claims={EMAIL_CLAIM: email})

    def test_returns_yes_when_the_user_watched_the_movie(self, fake_repos) -> None:
        fake_repos.make_user(user_id=1)
        fake_repos.make_movie(movie_id=1, title="Matrix", year=1999)
        fake_repos.make_watch_event(movie_id=1, user_id=1)

        with patched_repos(fake_repos, self._access_token()):
            result = has_user_watched_movie("Matrix")

        assert result.startswith("Sí, la viste")
        assert "'Matrix' (1999)" in result

    def test_returns_no_when_the_user_did_not_watch_the_movie(self, fake_repos) -> None:
        fake_repos.make_user(user_id=1)
        fake_repos.make_movie(movie_id=1, title="Matrix", year=1999)

        with patched_repos(fake_repos, self._access_token()):
            result = has_user_watched_movie("Matrix")

        assert result.startswith("No, todavía no viste")
        assert "'Matrix' (1999)" in result

    def test_prefers_exact_title_match_among_substring_matches(
        self, fake_repos
    ) -> None:
        fake_repos.make_user(user_id=1)
        fake_repos.make_movie(movie_id=1, title="Knives Out", year=2019)
        fake_repos.make_movie(
            movie_id=2,
            title="Glass Onion: A Knives Out Mystery",
            year=2022,
        )
        fake_repos.make_watch_event(movie_id=1, user_id=1)

        with patched_repos(fake_repos, self._access_token()):
            result = has_user_watched_movie("knives out")

        assert result.startswith("Sí, la viste")
        assert "'Knives Out' (2019)" in result
        assert "Glass Onion" not in result

    def test_lists_candidates_when_no_exact_match(self, fake_repos) -> None:
        fake_repos.make_user(user_id=1)
        fake_repos.make_movie(movie_id=1, title="The Matrix", year=1999)
        fake_repos.make_movie(movie_id=2, title="Matrix Reloaded", year=2003)

        with patched_repos(fake_repos, self._access_token()):
            result = has_user_watched_movie("Matrix")

        assert "varias películas" in result
        assert "1 - The Matrix (1999)" in result
        assert "2 - Matrix Reloaded (2003)" in result
        assert "id o año" in result

    def test_disambiguates_by_year(self, fake_repos) -> None:
        fake_repos.make_user(user_id=1)
        fake_repos.make_movie(movie_id=1, title="The Matrix", year=1999)
        fake_repos.make_movie(movie_id=2, title="Matrix Reloaded", year=2003)
        fake_repos.make_watch_event(movie_id=1, user_id=1)

        with patched_repos(fake_repos, self._access_token()):
            result = has_user_watched_movie("Matrix", year=1999)

        assert result.startswith("Sí, la viste")
        assert "'The Matrix' (1999)" in result

    def test_disambiguates_by_movie_id(self, fake_repos) -> None:
        fake_repos.make_user(user_id=1)
        fake_repos.make_movie(movie_id=1, title="The Matrix", year=1999)
        fake_repos.make_movie(movie_id=2, title="Matrix Reloaded", year=2003)

        with patched_repos(fake_repos, self._access_token()):
            result = has_user_watched_movie("Matrix", movie_id=2)

        assert result.startswith("No, todavía no viste")
        assert "'Matrix Reloaded' (2003)" in result

    def test_disambiguator_overrides_exact_match(self, fake_repos) -> None:
        fake_repos.make_user(user_id=1)
        fake_repos.make_movie(movie_id=1, title="Knives Out", year=2019)
        fake_repos.make_movie(
            movie_id=2,
            title="Glass Onion: A Knives Out Mystery",
            year=2022,
        )

        with patched_repos(fake_repos, self._access_token()):
            result = has_user_watched_movie("knives out", year=2022)

        assert result.startswith("No, todavía no viste")
        assert "'Glass Onion: A Knives Out Mystery' (2022)" in result

    def test_lists_multiple_exact_matches(self, fake_repos) -> None:
        fake_repos.make_user(user_id=1)
        fake_repos.make_movie(movie_id=5, title="The Avengers", year=2012)
        fake_repos.make_movie(movie_id=12, title="The Avengers", year=2012)

        with patched_repos(fake_repos, self._access_token()):
            result = has_user_watched_movie("The Avengers")

        assert "varias películas" in result
        assert "5 - The Avengers (2012)" in result
        assert "12 - The Avengers (2012)" in result

    def test_disambiguates_multiple_exact_matches_by_movie_id(self, fake_repos) -> None:
        fake_repos.make_user(user_id=1)
        fake_repos.make_movie(movie_id=5, title="The Avengers", year=2012)
        fake_repos.make_movie(movie_id=12, title="The Avengers", year=2012)
        fake_repos.make_watch_event(movie_id=12, user_id=1)

        with patched_repos(fake_repos, self._access_token()):
            result = has_user_watched_movie("The Avengers", movie_id=12)

        assert result.startswith("Sí, la viste")
        assert "'The Avengers' (2012)" in result

    def test_returns_message_when_the_disambiguator_matches_nothing(
        self, fake_repos
    ) -> None:
        fake_repos.make_user(user_id=1)
        fake_repos.make_movie(movie_id=1, title="The Matrix", year=1999)
        fake_repos.make_movie(movie_id=2, title="Matrix Reloaded", year=2003)

        with patched_repos(fake_repos, self._access_token()):
            result = has_user_watched_movie("Matrix", movie_id=999)

        assert result.startswith("No se encontró")

    def test_returns_message_when_there_are_no_matches(self, fake_repos) -> None:
        fake_repos.make_user(user_id=1)
        fake_repos.make_movie(movie_id=1, title="Matrix", year=1999)

        with patched_repos(fake_repos, self._access_token()):
            result = has_user_watched_movie("inexistente")

        assert result == "No se encontró ninguna película con el título 'inexistente'."

    def test_rejects_blank_title(self) -> None:
        with pytest.raises(ToolError):
            has_user_watched_movie("   ")

    def test_rejects_when_there_is_no_access_token(self) -> None:
        with patch("src.infra.mcp_server.get_access_token", return_value=None):
            with pytest.raises(ToolError):
                has_user_watched_movie("Matrix")

    def test_rejects_when_the_email_claim_is_missing(self) -> None:
        access_token = Mock(claims={})

        with patch("src.infra.mcp_server.get_access_token", return_value=access_token):
            with pytest.raises(ToolError):
                has_user_watched_movie("Matrix")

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
                has_user_watched_movie("Matrix")
