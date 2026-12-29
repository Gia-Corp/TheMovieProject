from contextlib import contextmanager
from unittest.mock import Mock, patch

import pytest
from mcp.server.mcpserver.exceptions import ToolError

from src.infra.mcp_server import mark_movies_watched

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


class TestMarkMoviesWatchedTool:
    def _access_token(
        self,
        email: str = "tester@example.com",
        scopes: list[str] | None = None,
        claims: dict | None = None,
    ) -> Mock:
        token_scopes = ["watch_events:write"] if scopes is None else scopes
        token_claims = claims if claims is not None else {EMAIL_CLAIM: email}
        return Mock(claims=token_claims, scopes=token_scopes)

    def test_marks_multiple_movies_as_watched(self, fake_repos) -> None:
        fake_repos.make_user(user_id=1)
        fake_repos.make_movie(movie_id=1, title="Matrix", year=1999)
        fake_repos.make_movie(movie_id=2, title="Finding Nemo", year=2003)

        with patched_repos(fake_repos, self._access_token()):
            result = mark_movies_watched(["Matrix", "Finding Nemo"])

        assert "Películas actualizadas con éxito:" in result
        assert "'Matrix' (1999): marcada como vista." in result
        assert "'Finding Nemo' (2003): marcada como vista." in result
        assert "Fallos:" not in result
        assert [event.movie_id for event in fake_repos.watch_events.watch_events] == [
            1,
            2,
        ]

    def test_marks_multiple_movies_as_unwatched(self, fake_repos) -> None:
        fake_repos.make_user(user_id=1)
        fake_repos.make_movie(movie_id=1, title="Matrix", year=1999)
        fake_repos.make_movie(movie_id=2, title="Finding Nemo", year=2003)
        fake_repos.make_watch_event(movie_id=1, user_id=1)
        fake_repos.make_watch_event(movie_id=2, user_id=1)

        with patched_repos(fake_repos, self._access_token()):
            result = mark_movies_watched(["Matrix", "Finding Nemo"], watched=False)

        assert "Películas actualizadas con éxito:" in result
        assert "'Matrix' (1999): desmarcada como vista." in result
        assert "'Finding Nemo' (2003): desmarcada como vista." in result
        assert "Fallos:" not in result
        assert fake_repos.watch_events.watch_events == []

    def test_returns_success_with_failures_section_when_some_fail(
        self, fake_repos
    ) -> None:
        fake_repos.make_user(user_id=1)
        fake_repos.make_movie(movie_id=1, title="Matrix", year=1999)

        with patched_repos(fake_repos, self._access_token()):
            result = mark_movies_watched(["Matrix", "Inexistente"])

        assert "Películas actualizadas con éxito:" in result
        assert "'Matrix' (1999): marcada como vista." in result
        assert "Fallos:" in result
        assert "'Inexistente': movie_not_found:" in result

    def test_returns_no_success_message_when_all_fail(self, fake_repos) -> None:
        fake_repos.make_user(user_id=1)

        with patched_repos(fake_repos, self._access_token()):
            result = mark_movies_watched(["Inexistente"])

        assert "No se pudo actualizar ninguna película." in result
        assert "Películas actualizadas con éxito:" not in result
        assert "Fallos:" in result
        assert "'Inexistente': movie_not_found:" in result

    def test_prefers_exact_title_match_case_insensitive(self, fake_repos) -> None:
        fake_repos.make_user(user_id=1)
        fake_repos.make_movie(movie_id=1, title="Casino")
        fake_repos.make_movie(movie_id=2, title="Casino Royale")

        with patched_repos(fake_repos, self._access_token()):
            result = mark_movies_watched(["casino"])

        assert "'Casino' (2012): marcada como vista." in result
        assert [event.movie_id for event in fake_repos.watch_events.watch_events] == [1]

    def test_resolves_single_substring_match(self, fake_repos) -> None:
        fake_repos.make_user(user_id=1)
        fake_repos.make_movie(movie_id=1, title="Casino Royale")

        with patched_repos(fake_repos, self._access_token()):
            result = mark_movies_watched(["casino"])

        assert "'Casino Royale' (2012): marcada como vista." in result
        assert [event.movie_id for event in fake_repos.watch_events.watch_events] == [1]

    def test_ambiguous_title_goes_to_failures(self, fake_repos) -> None:
        fake_repos.make_user(user_id=1)
        fake_repos.make_movie(movie_id=1, title="The Matrix", year=1999)
        fake_repos.make_movie(movie_id=2, title="Matrix Reloaded", year=2003)

        with patched_repos(fake_repos, self._access_token()):
            result = mark_movies_watched(["Matrix"])

        assert "No se pudo actualizar ninguna película." in result
        assert "Fallos:" in result
        assert "'Matrix': ambiguous_title:" in result
        assert fake_repos.watch_events.watch_events == []

    def test_marking_an_already_watched_movie_is_successful(self, fake_repos) -> None:
        fake_repos.make_user(user_id=1)
        fake_repos.make_movie(movie_id=1, title="Matrix", year=1999)
        fake_repos.make_watch_event(movie_id=1, user_id=1)

        with patched_repos(fake_repos, self._access_token()):
            result = mark_movies_watched(["Matrix"])

        assert "'Matrix' (1999): marcada como vista." in result
        assert "Fallos:" not in result
        assert len(fake_repos.watch_events.watch_events) == 1

    def test_blank_title_goes_to_failures(self, fake_repos) -> None:
        fake_repos.make_user(user_id=1)

        with patched_repos(fake_repos, self._access_token()):
            result = mark_movies_watched(["  "])

        assert "No se pudo actualizar ninguna película." in result
        assert "Fallos:" in result
        assert "titulo_requerido:" in result

    def test_rejects_empty_titles_list(self) -> None:
        with pytest.raises(ToolError):
            mark_movies_watched([])

    def test_rejects_when_the_user_lacks_the_write_scope(self, fake_repos) -> None:
        fake_repos.make_user(user_id=1)
        fake_repos.make_movie(movie_id=1, title="Matrix", year=1999)
        token = self._access_token(scopes=["watch_events:read"])

        with patched_repos(fake_repos, token):
            with pytest.raises(ToolError) as exc_info:
                mark_movies_watched(["Matrix"])

        assert "watch_events:write" in str(exc_info.value)
        assert fake_repos.watch_events.watch_events == []

    def test_rejects_when_there_is_no_access_token(self) -> None:
        with patch("src.infra.mcp_server.get_access_token", return_value=None):
            with pytest.raises(ToolError):
                mark_movies_watched(["Matrix"])

    def test_rejects_when_the_email_claim_is_missing(self, fake_repos) -> None:
        token = self._access_token(claims={})

        with patch("src.infra.mcp_server.get_access_token", return_value=token):
            with pytest.raises(ToolError):
                mark_movies_watched(["Matrix"])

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
                mark_movies_watched(["Matrix"])
