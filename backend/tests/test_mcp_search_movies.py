from unittest.mock import patch

import pytest
from mcp.server.mcpserver.exceptions import ToolError

from src.infra.mcp_server import buscar_peliculas_por_titulo


class TestBuscarPeliculasPorTituloTool:
    def test_returns_all_matching_titles(self, fake_repos) -> None:
        fake_repos.make_movie(movie_id=1, title="Matrix", year=1999)
        fake_repos.make_movie(movie_id=2, title="Matrix Reloaded", year=2003)
        fake_repos.make_movie(movie_id=3, title="Heat", year=1995)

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
            result = buscar_peliculas_por_titulo("matrix")

        assert "1 - Matrix (1999)" in result
        assert "2 - Matrix Reloaded (2003)" in result
        assert "Heat" not in result

    def test_returns_message_when_there_are_no_matches(self, fake_repos) -> None:
        fake_repos.make_movie(movie_id=1, title="Matrix")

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
            result = buscar_peliculas_por_titulo("inexistente")

        assert result == "No se encontraron películas con el título 'inexistente'."

    def test_rejects_blank_title(self) -> None:
        with pytest.raises(ToolError):
            buscar_peliculas_por_titulo("   ")
