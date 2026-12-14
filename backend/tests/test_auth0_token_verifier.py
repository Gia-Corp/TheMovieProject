import asyncio
from unittest.mock import Mock, patch

import jwt

from src.infra.auth.auth0_token_verifier import Auth0TokenVerifier


class TestAuth0TokenVerifier:
    def test_builds_jwks_url_with_a_single_slash(self) -> None:
        with patch(
            "src.infra.auth.auth0_token_verifier.jwt.PyJWKClient"
        ) as jwks_client:
            Auth0TokenVerifier(
                "https://tenant.us.auth0.com/", "https://example.com/mcp"
            )

        jwks_client.assert_called_once_with(
            "https://tenant.us.auth0.com/.well-known/jwks.json"
        )

    def test_returns_access_token_for_a_valid_token(self) -> None:
        claims = {
            "sub": "auth0|123",
            "exp": 9999999999,
            "azp": "client-id",
            "scope": "read write",
            "https://movieproject/email": "tester@example.com",
        }

        with (
            patch("src.infra.auth.auth0_token_verifier.jwt.PyJWKClient") as jwks_client,
            patch("src.infra.auth.auth0_token_verifier.jwt.decode") as decode,
        ):
            jwks_client.return_value.get_signing_key_from_jwt.return_value = Mock(
                key="public-key"
            )
            decode.return_value = claims
            verifier = Auth0TokenVerifier(
                "https://tenant.us.auth0.com/", "https://example.com/mcp"
            )

            access_token = asyncio.run(verifier.verify_token("the-token"))

        assert access_token is not None
        assert access_token.subject == "auth0|123"
        assert access_token.client_id == "client-id"
        assert access_token.scopes == ["read", "write"]
        assert access_token.expires_at == 9999999999
        assert access_token.resource == "https://example.com/mcp"
        assert access_token.claims == claims

    def test_returns_none_when_the_token_is_invalid(self) -> None:
        with (
            patch("src.infra.auth.auth0_token_verifier.jwt.PyJWKClient") as jwks_client,
            patch("src.infra.auth.auth0_token_verifier.jwt.decode") as decode,
        ):
            jwks_client.return_value.get_signing_key_from_jwt.return_value = Mock(
                key="public-key"
            )
            decode.side_effect = jwt.PyJWTError("invalid token")
            verifier = Auth0TokenVerifier(
                "https://tenant.us.auth0.com/", "https://example.com/mcp"
            )

            access_token = asyncio.run(verifier.verify_token("bad-token"))

        assert access_token is None
