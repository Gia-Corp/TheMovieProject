from pydantic import BaseModel
from .detail_watched_by_dto import DetailWatchedByDTO


class MovieDetailDTO(BaseModel):
    id: int
    title: str
    director: str
    year: int
    genre: str | None
    runtime: str | None
    plot: str | None
    poster_url: str | None
    imdb_rating: str | None
    rotten_tomatoes_rating: str | None
    metacritic_rating: str | None
    watched_by: DetailWatchedByDTO
