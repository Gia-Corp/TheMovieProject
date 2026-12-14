from unittest.mock import Mock, patch

import pytest
from mcp.server.mcpserver.exceptions import ToolError

from src.infra.mcp_server import whoami


class TestWhoamiTool:
    def test_returns_the_nickname_of_the_authenticated_user(self, fake_repos) -> None:
        fake_repos.make_user(
            user_id=1,
            nickname="tester",
            email="tester@example.com",
        )
        access_token = Mock(claims={"https://movieproject/email": "tester@example.com"})

        with (
            patch("src.infra.mcp_server.get_access_token", return_value=access_token),
            patch("src.infra.mcp_server.get_user_repo", return_value=fake_repos.users),
        ):
            assert whoami() == "tester"

    def test_rejects_when_there_is_no_access_token(self) -> None:
        with patch("src.infra.mcp_server.get_access_token", return_value=None):
            with pytest.raises(ToolError):
                whoami()

    def test_rejects_when_the_email_claim_is_missing(self) -> None:
        access_token = Mock(claims={})

        with patch("src.infra.mcp_server.get_access_token", return_value=access_token):
            with pytest.raises(ToolError):
                whoami()

    def test_rejects_when_the_user_is_not_in_the_sheet(self, fake_repos) -> None:
        access_token = Mock(
            claims={"https://movieproject/email": "missing@example.com"}
        )

        with (
            patch("src.infra.mcp_server.get_access_token", return_value=access_token),
            patch("src.infra.mcp_server.get_user_repo", return_value=fake_repos.users),
        ):
            with pytest.raises(ToolError):
                whoami()
