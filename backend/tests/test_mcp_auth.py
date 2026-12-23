import asyncio
from unittest.mock import Mock, patch

import pytest
from mcp.server.auth.provider import AccessToken
from mcp.server.mcpserver.exceptions import ToolError

from src.infra.auth.auth0_token_verifier import Auth0TokenVerifier
from src.infra.mcp_server import _require_scopes


def _access_token(
    scopes: list[str] | None = None,
    claims: dict | None = None,
) -> AccessToken:
    return AccessToken(
        token="the-token",
        client_id="client-id",
        scopes=scopes or [],
        expires_at=9999999999,
        resource="https://example.com/mcp",
        subject="auth0|123",
        claims=claims or {},
    )


class TestRequireScopes:
    def test_passes_when_all_required_scopes_are_present(self) -> None:
        access_token = _access_token(scopes=["movies:write"])

        _require_scopes(access_token, ["movies:write"])

    def test_passes_when_required_permissions_are_in_claims(self) -> None:
        access_token = _access_token(claims={"permissions": ["movies:write"]})

        _require_scopes(access_token, ["movies:write"])

    def test_passes_when_scopes_and_permissions_are_combined(self) -> None:
        access_token = _access_token(
            scopes=["read"],
            claims={"permissions": ["write"]},
        )

        _require_scopes(access_token, ["read", "write"])

    def test_raises_tool_error_when_required_scopes_are_missing(self) -> None:
        access_token = _access_token(scopes=["read"])

        with pytest.raises(ToolError):
            _require_scopes(access_token, ["read", "write"])

    def test_raises_tool_error_when_token_has_no_scopes_or_permissions(self) -> None:
        access_token = _access_token()

        with pytest.raises(ToolError):
            _require_scopes(access_token, ["movies:write"])

    def test_error_message_includes_the_missing_permissions(self) -> None:
        access_token = _access_token(scopes=["read"])

        with pytest.raises(ToolError) as exc_info:
            _require_scopes(access_token, ["read", "movies:write"])

        assert "movies:write" in str(exc_info.value)


class TestAuth0TokenVerifierPermissions:
    def test_keeps_the_permissions_claim_on_the_access_token(self) -> None:
        claims = {
            "sub": "auth0|123",
            "exp": 9999999999,
            "azp": "client-id",
            "scope": "read",
            "permissions": ["movies:write"],
        }

        with (
            patch("src.infra.auth.auth0_token_verifier.jwt.PyJWKClient") as jwks_client,
            patch(
                "src.infra.auth.auth0_token_verifier.jwt.decode",
                return_value=claims,
            ),
        ):
            jwks_client.return_value.get_signing_key_from_jwt.return_value = Mock(
                key="public-key"
            )
            verifier = Auth0TokenVerifier(
                "https://tenant.us.auth0.com/", "https://example.com/mcp"
            )
            access_token = asyncio.run(verifier.verify_token("the-token"))

        assert access_token is not None
        assert access_token.claims["permissions"] == ["movies:write"]

    def test_splits_the_scope_claim_into_scopes(self) -> None:
        claims = {
            "sub": "auth0|123",
            "exp": 9999999999,
            "azp": "client-id",
            "scope": "read movies:write",
        }

        with (
            patch("src.infra.auth.auth0_token_verifier.jwt.PyJWKClient") as jwks_client,
            patch(
                "src.infra.auth.auth0_token_verifier.jwt.decode",
                return_value=claims,
            ),
        ):
            jwks_client.return_value.get_signing_key_from_jwt.return_value = Mock(
                key="public-key"
            )
            verifier = Auth0TokenVerifier(
                "https://tenant.us.auth0.com/", "https://example.com/mcp"
            )
            access_token = asyncio.run(verifier.verify_token("the-token"))

        assert access_token is not None
        assert access_token.scopes == ["read", "movies:write"]
