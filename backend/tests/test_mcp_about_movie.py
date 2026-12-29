from contextlib import contextmanager
from unittest.mock import patch

import pytest
from mcp.server.mcpserver.exceptions import ToolError

from src.infra.mcp_server import about_movie


@contextmanager
def patched_repos(fake_repos):
    with (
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


class TestAboutMovieTool:
    def test_returns_plot_and_complementary_data(self, fake_repos) -> None:
        fake_repos.make_movie(
            movie_id=1,
            title="Matrix",
            director="Lana Wachowski, Lilly Wachowski",
            year=1999,
            runtime="136 min",
            plot="Una hacker descubre que la realidad es una simulación.",
            genre="Action, Sci-Fi",
            imdb_rating="7.5/10",
            rotten_tomatoes_rating="90%",
            metacritic_rating="72/100",
        )

        with patched_repos(fake_repos):
            result = about_movie("Matrix")

        assert "Sinopsis de 'Matrix' (1999)" in result
        assert "Una hacker descubre que la realidad es una simulación." in result
        assert "Director: Lana Wachowski, Lilly Wachowski" in result
        assert "Duración: 136 min" in result
        assert "Género: Action, Sci-Fi" in result
        assert result.splitlines()[-3:] == [
            "IMDB: 7.5/10",
            "Rotten Tomatoes: 90%",
            "Metacritic: 72/100",
        ]

    def test_omits_missing_complementary_data(self, fake_repos) -> None:
        fake_repos.make_movie(
            movie_id=1,
            title="Matrix",
            director="Lana Wachowski",
            year=1999,
            plot="Una hacker descubre que la realidad es una simulación.",
        )

        with patched_repos(fake_repos):
            result = about_movie("Matrix")

        assert "Sinopsis de 'Matrix' (1999)" in result
        assert "Director: Lana Wachowski" in result
        assert "Duración:" not in result
        assert "Género:" not in result
        assert "IMDB:" not in result
        assert "Rotten Tomatoes:" not in result
        assert "Metacritic:" not in result

    def test_includes_only_present_ratings(self, fake_repos) -> None:
        fake_repos.make_movie(
            movie_id=1,
            title="Matrix",
            year=1999,
            plot="Una hacker descubre que la realidad es una simulación.",
            imdb_rating="8.7/10",
        )

        with patched_repos(fake_repos):
            result = about_movie("Matrix")

        assert "IMDB: 8.7/10" in result
        assert "Rotten Tomatoes:" not in result
        assert "Metacritic:" not in result

    def test_prefers_exact_title_match_among_substring_matches(
        self, fake_repos
    ) -> None:
        fake_repos.make_movie(
            movie_id=1, title="Knives Out", year=2019, plot="Misterio familiar."
        )
        fake_repos.make_movie(
            movie_id=2,
            title="Glass Onion: A Knives Out Mystery",
            year=2022,
            plot="Misterio en una isla.",
        )

        with patched_repos(fake_repos):
            result = about_movie("knives out")

        assert "Sinopsis de 'Knives Out' (2019)" in result
        assert "Misterio familiar." in result
        assert "Glass Onion" not in result

    def test_lists_candidates_when_no_exact_match(self, fake_repos) -> None:
        fake_repos.make_movie(movie_id=1, title="The Matrix", year=1999)
        fake_repos.make_movie(movie_id=2, title="Matrix Reloaded", year=2003)

        with patched_repos(fake_repos):
            result = about_movie("Matrix")

        assert "varias películas" in result
        assert "1 - The Matrix (1999)" in result
        assert "2 - Matrix Reloaded (2003)" in result
        assert "id o año" in result

    def test_disambiguates_by_year(self, fake_repos) -> None:
        fake_repos.make_movie(
            movie_id=1, title="The Matrix", year=1999, plot="La original."
        )
        fake_repos.make_movie(
            movie_id=2, title="Matrix Reloaded", year=2003, plot="La secuela."
        )

        with patched_repos(fake_repos):
            result = about_movie("Matrix", year=1999)

        assert "Sinopsis de 'The Matrix' (1999)" in result
        assert "La original." in result

    def test_disambiguates_by_movie_id(self, fake_repos) -> None:
        fake_repos.make_movie(
            movie_id=1, title="The Matrix", year=1999, plot="La original."
        )
        fake_repos.make_movie(
            movie_id=2, title="Matrix Reloaded", year=2003, plot="La secuela."
        )

        with patched_repos(fake_repos):
            result = about_movie("Matrix", movie_id=2)

        assert "Sinopsis de 'Matrix Reloaded' (2003)" in result
        assert "La secuela." in result

    def test_disambiguator_overrides_exact_match(self, fake_repos) -> None:
        fake_repos.make_movie(
            movie_id=1, title="Knives Out", year=2019, plot="Misterio familiar."
        )
        fake_repos.make_movie(
            movie_id=2,
            title="Glass Onion: A Knives Out Mystery",
            year=2022,
            plot="Misterio en una isla.",
        )

        with patched_repos(fake_repos):
            result = about_movie("knives out", year=2022)

        assert "Sinopsis de 'Glass Onion: A Knives Out Mystery' (2022)" in result
        assert "Misterio en una isla." in result

    def test_lists_multiple_exact_matches(self, fake_repos) -> None:
        fake_repos.make_movie(movie_id=5, title="The Avengers", year=2012)
        fake_repos.make_movie(movie_id=12, title="The Avengers", year=2012)

        with patched_repos(fake_repos):
            result = about_movie("The Avengers")

        assert "varias películas" in result
        assert "5 - The Avengers (2012)" in result
        assert "12 - The Avengers (2012)" in result

    def test_disambiguates_multiple_exact_matches_by_movie_id(self, fake_repos) -> None:
        fake_repos.make_movie(
            movie_id=5, title="The Avengers", year=2012, plot="Versión uno."
        )
        fake_repos.make_movie(
            movie_id=12, title="The Avengers", year=2012, plot="Versión doce."
        )

        with patched_repos(fake_repos):
            result = about_movie("The Avengers", movie_id=12)

        assert "Sinopsis de 'The Avengers' (2012)" in result
        assert "Versión doce." in result

    def test_returns_message_when_the_disambiguator_matches_nothing(
        self, fake_repos
    ) -> None:
        fake_repos.make_movie(movie_id=1, title="The Matrix", year=1999)
        fake_repos.make_movie(movie_id=2, title="Matrix Reloaded", year=2003)

        with patched_repos(fake_repos):
            result = about_movie("Matrix", movie_id=999)

        assert result.startswith("No se encontró")

    def test_returns_message_when_there_are_no_matches(self, fake_repos) -> None:
        fake_repos.make_movie(movie_id=1, title="Matrix", year=1999)

        with patched_repos(fake_repos):
            result = about_movie("inexistente")

        assert result == "No se encontró ninguna película con el título 'inexistente'."

    def test_rejects_blank_title(self) -> None:
        with pytest.raises(ToolError):
            about_movie("   ")
