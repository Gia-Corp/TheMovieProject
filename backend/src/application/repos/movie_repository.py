from typing import Optional, Protocol

from src.application.pagination import Page
from src.domain import Movie


class MovieRepository(Protocol):
    def get_all_by_page(self, page: Page) -> list[Movie]: ...

    def get_all(self) -> list[Movie]: ...

    def get_all_by_criteria(
        self,
        title: Optional[str] = None,
        director: Optional[str] = None,
        year: Optional[int] = None,
        genre: Optional[str] = None,
    ) -> list[Movie]: ...

    def get_by_id(self, movie_id: int) -> Movie: ...

    def total_movies(self) -> int: ...

    def exists_by_title(self, title: str) -> bool: ...

    def add(self, movie: Movie) -> Movie: ...

    def save(self, movie: Movie) -> Movie: ...

    def delete(self, movie_id: int) -> None: ...
