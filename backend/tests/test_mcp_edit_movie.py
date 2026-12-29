from contextlib import contextmanager
from unittest.mock import Mock, patch

import pytest
from mcp.server.mcpserver.exceptions import ToolError

from src.infra.mcp_server import edit_movie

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


class TestEditMovieTool:
    def _access_token(
        self,
        email: str = "tester@example.com",
        scopes: list[str] | None = None,
        claims: dict | None = None,
    ) -> Mock:
        token_scopes = ["movies:write"] if scopes is None else scopes
        token_claims = claims if claims is not None else {EMAIL_CLAIM: email}
        return Mock(claims=token_claims, scopes=token_scopes)

    def test_edits_a_single_field(self, fake_repos) -> None:
        fake_repos.make_user(user_id=1)
        movie = fake_repos.make_movie(
            movie_id=1,
            title="Matrix",
            director="Lana Wachowski, Lilly Wachowski",
            year=1999,
        )

        with patched_repos(fake_repos, self._access_token()):
            result = edit_movie("Matrix", director="Lana Wachowski")

        assert movie.director == "Lana Wachowski"
        assert "Se editó 'Matrix' (1999):" in result
        assert "director: Lana Wachowski" in result

    def test_edits_multiple_fields(self, fake_repos) -> None:
        fake_repos.make_user(user_id=1)
        movie = fake_repos.make_movie(
            movie_id=1,
            title="Matrix",
            year=1999,
            plot="Sinopsis vieja",
            genre="Action",
            runtime="136 min",
        )

        with patched_repos(fake_repos, self._access_token()):
            result = edit_movie(
                "Matrix",
                plot="Sinopsis nueva",
                genre="Sci-Fi",
                runtime="150 min",
                poster_url="https://example.com/poster.jpg",
            )

        assert movie.plot == "Sinopsis nueva"
        assert movie.genre == "Sci-Fi"
        assert movie.runtime == "150 min"
        assert movie.poster_url == "https://example.com/poster.jpg"
        assert "plot: Sinopsis nueva" in result
        assert "genre: Sci-Fi" in result
        assert "runtime: 150 min" in result
        assert "poster_url: https://example.com/poster.jpg" in result

    def test_edits_title_and_year(self, fake_repos) -> None:
        fake_repos.make_user(user_id=1)
        movie = fake_repos.make_movie(movie_id=1, title="Matrix", year=1999)

        with patched_repos(fake_repos, self._access_token()):
            result = edit_movie("Matrix", new_title="The Matrix", new_year=2000)

        assert movie.title == "The Matrix"
        assert movie.year == 2000
        assert "Se editó 'Matrix' (1999):" in result
        assert "title: The Matrix" in result
        assert "year: 2000" in result

    def test_strips_text_values(self, fake_repos) -> None:
        fake_repos.make_user(user_id=1)
        movie = fake_repos.make_movie(movie_id=1, title="Matrix", year=1999)

        with patched_repos(fake_repos, self._access_token()):
            edit_movie("Matrix", director="  Lana Wachowski  ")

        assert movie.director == "Lana Wachowski"

    def test_normalizes_runtime_to_x_min(self, fake_repos) -> None:
        fake_repos.make_user(user_id=1)
        movie = fake_repos.make_movie(movie_id=1, title="Matrix", year=1999)

        with patched_repos(fake_repos, self._access_token()):
            result = edit_movie("Matrix", runtime="117")

        assert movie.runtime == "117 min"
        assert "runtime: 117 min" in result

    def test_keeps_runtime_already_in_x_min_format(self, fake_repos) -> None:
        fake_repos.make_user(user_id=1)
        movie = fake_repos.make_movie(movie_id=1, title="Matrix", year=1999)

        with patched_repos(fake_repos, self._access_token()):
            result = edit_movie("Matrix", runtime="117 min")

        assert movie.runtime == "117 min"
        assert "runtime: 117 min" in result

    def test_normalizes_runtime_case_and_spacing(self, fake_repos) -> None:
        fake_repos.make_user(user_id=1)
        movie = fake_repos.make_movie(movie_id=1, title="Matrix", year=1999)

        with patched_repos(fake_repos, self._access_token()):
            edit_movie("Matrix", runtime="  117   MIN ")

        assert movie.runtime == "117 min"

    def test_rejects_runtime_without_space_before_min(self, fake_repos) -> None:
        fake_repos.make_user(user_id=1)
        movie = fake_repos.make_movie(
            movie_id=1, title="Matrix", year=1999, runtime="136 min"
        )

        with patched_repos(fake_repos, self._access_token()):
            with pytest.raises(ToolError):
                edit_movie("Matrix", runtime="117min")

        assert movie.runtime == "136 min"

    def test_rejects_non_numeric_runtime(self, fake_repos) -> None:
        fake_repos.make_user(user_id=1)
        movie = fake_repos.make_movie(
            movie_id=1, title="Matrix", year=1999, runtime="136 min"
        )

        with patched_repos(fake_repos, self._access_token()):
            with pytest.raises(ToolError):
                edit_movie("Matrix", runtime="dos horas")

        assert movie.runtime == "136 min"

    def test_converts_na_runtime_to_none(self, fake_repos) -> None:
        fake_repos.make_user(user_id=1)
        movie = fake_repos.make_movie(
            movie_id=1, title="Matrix", year=1999, runtime="136 min"
        )

        with patched_repos(fake_repos, self._access_token()):
            result = edit_movie("Matrix", runtime="N/A")

        assert movie.runtime is None
        assert "runtime: (sin valor)" in result

    def test_prefers_exact_title_match_among_substring_matches(
        self, fake_repos
    ) -> None:
        fake_repos.make_user(user_id=1)
        exact = fake_repos.make_movie(
            movie_id=1, title="Knives Out", year=2019, director="Rian Johnson"
        )
        other = fake_repos.make_movie(
            movie_id=2,
            title="Glass Onion: A Knives Out Mystery",
            year=2022,
            director="Rian Johnson",
        )

        with patched_repos(fake_repos, self._access_token()):
            result = edit_movie("knives out", director="Nuevo director")

        assert exact.director == "Nuevo director"
        assert other.director == "Rian Johnson"
        assert "Se editó 'Knives Out' (2019):" in result

    def test_lists_candidates_when_no_exact_match(self, fake_repos) -> None:
        fake_repos.make_user(user_id=1)
        fake_repos.make_movie(movie_id=1, title="The Matrix", year=1999)
        fake_repos.make_movie(movie_id=2, title="Matrix Reloaded", year=2003)

        with patched_repos(fake_repos, self._access_token()):
            result = edit_movie("Matrix", director="Nuevo director")

        assert "varias películas" in result
        assert "1 - The Matrix (1999)" in result
        assert "2 - Matrix Reloaded (2003)" in result
        assert "id o año" in result

    def test_disambiguates_by_year(self, fake_repos) -> None:
        fake_repos.make_user(user_id=1)
        original = fake_repos.make_movie(
            movie_id=1, title="The Matrix", year=1999, director="Lana"
        )
        sequel = fake_repos.make_movie(
            movie_id=2, title="Matrix Reloaded", year=2003, director="Lana"
        )

        with patched_repos(fake_repos, self._access_token()):
            result = edit_movie("Matrix", year=1999, director="Nuevo director")

        assert original.director == "Nuevo director"
        assert sequel.director == "Lana"
        assert "Se editó 'The Matrix' (1999):" in result

    def test_disambiguates_by_movie_id(self, fake_repos) -> None:
        fake_repos.make_user(user_id=1)
        original = fake_repos.make_movie(
            movie_id=1, title="The Matrix", year=1999, director="Lana"
        )
        sequel = fake_repos.make_movie(
            movie_id=2, title="Matrix Reloaded", year=2003, director="Lana"
        )

        with patched_repos(fake_repos, self._access_token()):
            result = edit_movie("Matrix", movie_id=2, director="Nuevo director")

        assert original.director == "Lana"
        assert sequel.director == "Nuevo director"
        assert "Se editó 'Matrix Reloaded' (2003):" in result

    def test_returns_message_when_the_disambiguator_matches_nothing(
        self, fake_repos
    ) -> None:
        fake_repos.make_user(user_id=1)
        fake_repos.make_movie(movie_id=1, title="The Matrix", year=1999)
        fake_repos.make_movie(movie_id=2, title="Matrix Reloaded", year=2003)

        with patched_repos(fake_repos, self._access_token()):
            result = edit_movie("Matrix", movie_id=999, director="Nuevo director")

        assert result == "No se encontró ninguna película con el título 'Matrix'."

    def test_returns_message_when_there_are_no_matches(self, fake_repos) -> None:
        fake_repos.make_user(user_id=1)
        fake_repos.make_movie(movie_id=1, title="Matrix", year=1999)

        with patched_repos(fake_repos, self._access_token()):
            result = edit_movie("inexistente", director="Nuevo director")

        assert result == "No se encontró ninguna película con el título 'inexistente'."

    def test_rejects_blank_title(self) -> None:
        with pytest.raises(ToolError):
            edit_movie("   ", director="Nuevo director")

    def test_rejects_when_no_fields_are_provided(self, fake_repos) -> None:
        fake_repos.make_user(user_id=1)
        fake_repos.make_movie(movie_id=1, title="Matrix", year=1999)

        with patched_repos(fake_repos, self._access_token()):
            with pytest.raises(ToolError) as exc_info:
                edit_movie("Matrix")

        assert "al menos un campo" in str(exc_info.value)

    def test_rejects_blank_editable_text_field(self, fake_repos) -> None:
        fake_repos.make_user(user_id=1)
        fake_repos.make_movie(movie_id=1, title="Matrix", year=1999)

        with patched_repos(fake_repos, self._access_token()):
            with pytest.raises(ToolError):
                edit_movie("Matrix", director="   ")

    def test_rejects_negative_year(self, fake_repos) -> None:
        fake_repos.make_user(user_id=1)
        fake_repos.make_movie(movie_id=1, title="Matrix", year=1999)

        with patched_repos(fake_repos, self._access_token()):
            with pytest.raises(ToolError):
                edit_movie("Matrix", new_year=-1)

    def test_rejects_when_the_user_lacks_the_write_scope(self, fake_repos) -> None:
        fake_repos.make_user(user_id=1)
        movie = fake_repos.make_movie(
            movie_id=1, title="Matrix", year=1999, director="Lana"
        )
        token = self._access_token(scopes=["movies:read"])

        with patched_repos(fake_repos, token):
            with pytest.raises(ToolError) as exc_info:
                edit_movie("Matrix", director="Nuevo director")

        assert "movies:write" in str(exc_info.value)
        assert movie.director == "Lana"

    def test_rejects_when_there_is_no_access_token(self) -> None:
        with patch("src.infra.mcp_server.get_access_token", return_value=None):
            with pytest.raises(ToolError):
                edit_movie("Matrix", director="Nuevo director")

    def test_rejects_when_the_email_claim_is_missing(self, fake_repos) -> None:
        token = self._access_token(claims={})

        with patch("src.infra.mcp_server.get_access_token", return_value=token):
            with pytest.raises(ToolError):
                edit_movie("Matrix", director="Nuevo director")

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
                edit_movie("Matrix", director="Nuevo director")
