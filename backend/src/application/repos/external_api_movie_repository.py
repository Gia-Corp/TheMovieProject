from typing import Optional, Protocol


class ExternalMovieRepository(Protocol):
    async def get_by_title_and_year(
        self, title: str, year: Optional[int] = None
    ) -> dict: ...
