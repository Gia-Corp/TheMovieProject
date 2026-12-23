from contextlib import contextmanager
from unittest.mock import patch

import pytest
from mcp.server.mcpserver.exceptions import ToolError

from src.infra.mcp_server import search_movies_by_director


@contextmanager
def _patched_repos(fake_repos):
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


class TestSearchMoviesByDirectorTool:
    def test_returns_all_movies_whose_director_contains_input(self, fake_repos):
        fake_repos.make_movie(movie_id=1, title="Argo", director="Ben Affleck")
        fake_repos.make_movie(
            movie_id=2, title="Good Will Hunting", director="Gus Van Sant"
        )
        fake_repos.make_movie(
            movie_id=3,
            title="The Last Duel",
            director="Ridley Scott, Matt Damon, Ben Affleck",
        )

        with _patched_repos(fake_repos):
            result = search_movies_by_director("ben affleck")

        assert "1 - Argo (2012)" in result
        assert "3 - The Last Duel (2012)" in result
        assert "Good Will Hunting" not in result

    def test_returns_movies_ordered_by_year(self, fake_repos):
        fake_repos.make_movie(
            movie_id=1, title="Argo", director="Ben Affleck", year=2012
        )
        fake_repos.make_movie(
            movie_id=2,
            title="The Last Duel",
            director="Ridley Scott, Matt Damon, Ben Affleck",
            year=2021,
        )
        fake_repos.make_movie(
            movie_id=3, title="The Town", director="Ben Affleck", year=2010
        )

        with _patched_repos(fake_repos):
            result = search_movies_by_director("ben affleck")

        assert result.splitlines() == [
            "3 - The Town (2010)",
            "1 - Argo (2012)",
            "2 - The Last Duel (2021)",
        ]

    def test_returns_message_when_no_matches(self, fake_repos):
        fake_repos.make_movie(movie_id=1, title="Argo", director="Ben Affleck")

        with _patched_repos(fake_repos):
            result = search_movies_by_director("inexistente")

        assert result == "No se encontraron películas del director 'inexistente'."

    def test_rejects_blank_director(self):
        with pytest.raises(ToolError):
            search_movies_by_director("   ")
