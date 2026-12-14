from typing import Optional, Protocol


class ExternalTokenVerifier(Protocol):
    async def verify_token(self, token: str) -> Optional[dict]: ...
