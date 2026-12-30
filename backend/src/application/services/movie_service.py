import math
import random
from typing import Optional

from src.application.dtos import CreateMovieDTO, UpdateMovieDTO
from src.application.pagination import Page
from src.application.repos import (
    ExternalMovieRepository,
    MovieRepository,
    UserRepository,
    WatchEventRepository,
)
from src.domain import Movie, WatchEvent
from src.infra import (
    MovieAlreadyExistsError,
    MovieNotFoundError,
    PageOutOfBoundsError,
    UserNotFoundError,
)

RATINGS_SOURCES = {
    "Internet Movie Database": "imdb_rating",
    "Rotten Tomatoes": "rotten_tomatoes_rating",
    "Metacritic": "metacritic_rating",
}


def _extract_ratings(movie_info: dict) -> dict:
    ratings = {field: None for field in RATINGS_SOURCES.values()}
    raw_ratings = movie_info.get("Ratings")
    if not isinstance(raw_ratings, list):
        return ratings

    for rating in raw_ratings:
        if not isinstance(rating, dict):
            continue
        field = RATINGS_SOURCES.get(rating.get("Source"))
        value = rating.get("Value")
        if field and value and value != "N/A":
            ratings[field] = value
    return ratings


class MovieService:
    def __init__(
        self,
        movie_repo: MovieRepository,
        user_repo: UserRepository,
        watch_event_repo: WatchEventRepository,
        external_api_movie_repo: ExternalMovieRepository,
    ):
        self._movie_repo = movie_repo
        self._user_repo = user_repo
        self._watch_event_repo = watch_event_repo
        self._external_api_movie_repo = external_api_movie_repo

    # MIN = 3 CALLS, MAX = 5 CALLS
    def get_movies(
        self,
        page: Page,
        title: Optional[str] = None,
        director: Optional[str] = None,
        year: Optional[int] = None,
        genre: Optional[str] = None,
    ) -> tuple[list[Movie], int]:
        if title or director or year is not None or genre:
            movies = self._movie_repo.get_all_by_criteria(  # 1 CALL
                title, director, year, genre
            )

            start = page.number * page.size - page.size
            end = page.number * page.size
            movie_count = len(movies)

            page_count = math.ceil(movie_count / page.size)
            if page.number > page_count:
                raise PageOutOfBoundsError()

            movies = movies[start:end]
        else:
            movies = self._movie_repo.get_all_by_page(page)  # 2 CALLS
            movie_count = self._movie_repo.total_movies()  # 1 CALL

        return movies, movie_count

    # 1 CALL
    def get_movie(self, movie_id: int) -> Movie:
        return self._movie_repo.get_by_id(movie_id)  # 1 CALL

    # 7 CALLS
    async def create_movie(self, movie_dto: CreateMovieDTO) -> Movie:
        movie_exists = self._movie_repo.exists_by_title(movie_dto.title)  # 1 CALL
        if movie_exists:
            raise MovieAlreadyExistsError()

        movie_info = await self._external_api_movie_repo.get_by_title_and_year(
            movie_dto.title, movie_dto.year
        )  # 1 CALL

        if movie_dto.watched_by:
            users_exist = self._user_repo.all_exist(movie_dto.watched_by)  # 1 CALL
            if not users_exist:
                raise UserNotFoundError()

        genre = movie_dto.genre or movie_info.get("Genre")
        ratings = _extract_ratings(movie_info)

        movie = Movie(
            id=1,
            title=movie_info["Title"],
            director=movie_info["Director"],
            year=int(movie_info["Year"]),
            runtime=movie_info["Runtime"] if movie_info["Runtime"] != "N/A" else None,
            plot=movie_info["Plot"] if movie_info["Plot"] != "N/A" else None,
            poster_url=movie_info["Poster"] if movie_info["Poster"] != "N/A" else None,
            genre=genre if genre and genre != "N/A" else None,
            imdb_rating=ratings["imdb_rating"],
            rotten_tomatoes_rating=ratings["rotten_tomatoes_rating"],
            metacritic_rating=ratings["metacritic_rating"],
        )
        movie = self._movie_repo.add(movie)  # 2 CALLS

        watch_events = [
            WatchEvent(movie_id=movie.id, user_id=u) for u in movie_dto.watched_by
        ]
        self._watch_event_repo.add_many(watch_events)  # 2 CALLS

        return movie

    # 3 CALLS
    def update_movie(self, movie_id: int, movie_dto: UpdateMovieDTO) -> Movie:
        movie = self._movie_repo.get_by_id(movie_id)  # 1 CALL

        if movie_dto.title:
            movie.title = movie_dto.title

        if movie_dto.director:
            movie.director = movie_dto.director

        if movie_dto.year:
            movie.year = movie_dto.year

        if "runtime" in movie_dto.model_fields_set:
            movie.runtime = movie_dto.runtime

        if movie_dto.plot:
            movie.plot = movie_dto.plot

        if movie_dto.poster_url:
            movie.poster_url = movie_dto.poster_url

        if movie_dto.genre:
            movie.genre = movie_dto.genre

        if "imdb_rating" in movie_dto.model_fields_set:
            movie.imdb_rating = movie_dto.imdb_rating

        if "rotten_tomatoes_rating" in movie_dto.model_fields_set:
            movie.rotten_tomatoes_rating = movie_dto.rotten_tomatoes_rating

        if "metacritic_rating" in movie_dto.model_fields_set:
            movie.metacritic_rating = movie_dto.metacritic_rating

        movie.validate()
        return self._movie_repo.save(movie)  # 2 CALLS

    # 4 CALLS
    def delete_movie(self, movie_id: int) -> None:
        self._movie_repo.delete(movie_id)  # 2 CALLS
        self._watch_event_repo.delete_by_movie_id(movie_id)  # 2 CALLS

    # 1 CALL
    def search_by_title(self, title: str) -> list[Movie]:
        return self._movie_repo.get_all_by_criteria(title=title)  # 1 CALL

    # 1 CALL
    def search_by_director(self, director: str) -> list[Movie]:
        movies = self._movie_repo.get_all_by_criteria(director=director)  # 1 CALL
        return sorted(movies, key=lambda movie: movie.year)

    # 2 CALLS
    def recommend_movies_by_genre(
        self,
        genre: str,
        user_id: int,
        limit: int = 5,
    ) -> list[Movie]:
        movies = self._movie_repo.get_all_by_criteria(genre=genre)  # 1 CALL
        watch_events = self._watch_event_repo.get_all_by_user_id(user_id)  # 1 CALL
        watched_movie_ids = {watch_event.movie_id for watch_event in watch_events}
        unwatched_movies = [
            movie for movie in movies if movie.id not in watched_movie_ids
        ]

        if not unwatched_movies:
            return []

        count = min(limit, len(unwatched_movies))
        return random.sample(unwatched_movies, count)

    # 1 CALL
    def _resolve_movie(
        self,
        title: str,
        movie_id: Optional[int] = None,
        year: Optional[int] = None,
    ) -> dict:
        try:
            movies = self.search_by_title(title)  # 1 CALL
        except MovieNotFoundError:
            return {"status": "not_found"}

        if movie_id is not None:
            movies = [movie for movie in movies if movie.id == movie_id]

        if year is not None:
            movies = [movie for movie in movies if movie.year == year]

        if not movies:
            return {"status": "not_found"}

        if movie_id is None and year is None:
            normalized_title = title.strip().lower()
            exact_matches = [
                movie
                for movie in movies
                if movie.title.strip().lower() == normalized_title
            ]
            movies = exact_matches or movies

        if len(movies) > 1:
            return {"status": "ambiguous", "movies": movies}

        return {"status": "ok", "movie": movies[0]}

    # 1 CALL (2 si se resuelve a una única película)
    def about_movie(
        self,
        title: str,
        movie_id: Optional[int] = None,
        year: Optional[int] = None,
    ) -> dict:
        result = self._resolve_movie(title, movie_id, year)
        if result["status"] != "ok":
            return result

        return {"status": "ok", "movie": result["movie"]}

    # 1 CALL (2 si se resuelve a una única película)
    def has_user_watched_movie(
        self,
        title: str,
        user_id: int,
        movie_id: Optional[int] = None,
        year: Optional[int] = None,
    ) -> dict:
        result = self._resolve_movie(title, movie_id, year)
        if result["status"] != "ok":
            return result

        return self._watched_status(result["movie"], user_id)

    # 3 CALLS (1 si no se resuelve a una única película)
    def who_watched_movie(
        self,
        title: str,
        movie_id: Optional[int] = None,
        year: Optional[int] = None,
    ) -> dict:
        result = self._resolve_movie(title, movie_id, year)
        if result["status"] != "ok":
            return result

        movie = result["movie"]
        watch_events = self._watch_event_repo.get_all_by_movie_id(movie.id)  # 1 CALL
        user_ids = {watch_event.user_id for watch_event in watch_events}
        users = [
            user
            for user in self._user_repo.get_all()  # 1 CALL
            if user.id in user_ids
        ]
        return {"status": "ok", "movie": movie, "users": users}

    def _watched_status(self, movie: Movie, user_id: int) -> dict:
        watch_events = self._watch_event_repo.get_all_by_movie_id(movie.id)  # 1 CALL
        user_watch_event = next(
            (
                watch_event
                for watch_event in watch_events
                if watch_event.user_id == user_id
            ),
            None,
        )

        if user_watch_event is None:
            return {"status": "not_watched", "movie": movie}

        return {
            "status": "watched",
            "movie": movie,
            "watched_at": user_watch_event.watched_at,
        }
