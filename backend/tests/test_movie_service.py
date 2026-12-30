import asyncio

import pytest

from src.application.dtos import CreateMovieDTO, UpdateMovieDTO
from src.application.pagination import Page
from src.application.services import MovieService
from src.infra import (
    MovieAlreadyExistsError,
    MovieNotFoundError,
    PageOutOfBoundsError,
    UserNotFoundError,
)


def _seed_external_movie(fake_repos, title: str = "Argo", year: int = 2012) -> None:
    fake_repos.external_api.movies[(title.strip().lower(), year)] = {
        "Title": title,
        "Director": "Ben Affleck",
        "Year": str(year),
        "Runtime": "N/A",
        "Plot": "N/A",
        "Poster": "N/A",
        "Genre": "Drama, Thriller",
        "Ratings": [
            {"Source": "Internet Movie Database", "Value": "7.5/10"},
            {"Source": "Rotten Tomatoes", "Value": "90%"},
            {"Source": "Metacritic", "Value": "72/100"},
        ],
    }


class TestMovieService:
    def _service(self, fake_repos) -> MovieService:
        return MovieService(
            fake_repos.movies,
            fake_repos.users,
            fake_repos.watch_events,
            fake_repos.external_api,
        )

    def test_get_movies_returns_page_and_total_count(self, fake_repos) -> None:
        fake_repos.make_movie(movie_id=1, title="Argo")
        fake_repos.make_movie(movie_id=2, title="Heat")
        service = self._service(fake_repos)

        movies, movie_count = service.get_movies(Page(1, 10))

        assert [movie.title for movie in movies] == ["Argo", "Heat"]
        assert movie_count == 2

    def test_get_movies_filters_by_criteria(self, fake_repos) -> None:
        fake_repos.make_movie(
            movie_id=1, title="Argo", director="Ben Affleck", year=2012
        )
        fake_repos.make_movie(
            movie_id=2, title="Heat", director="Michael Mann", year=1995
        )
        service = self._service(fake_repos)

        movies, movie_count = service.get_movies(Page(1, 10), director="affleck")

        assert [movie.title for movie in movies] == ["Argo"]
        assert movie_count == 1

    def test_get_movies_raises_when_page_is_out_of_bounds(self, fake_repos) -> None:
        fake_repos.make_movie(movie_id=1, title="Argo")
        service = self._service(fake_repos)

        with pytest.raises(PageOutOfBoundsError):
            service.get_movies(Page(2, 10))

    def test_get_movies_raises_when_filter_matches_nothing(self, fake_repos) -> None:
        fake_repos.make_movie(movie_id=1, title="Argo", director="Ben Affleck")
        service = self._service(fake_repos)

        with pytest.raises(MovieNotFoundError):
            service.get_movies(Page(1, 10), director="nolan")

    def test_get_movie_returns_entity(self, fake_repos) -> None:
        movie = fake_repos.make_movie(movie_id=1, title="Argo")
        service = self._service(fake_repos)

        assert service.get_movie(1) is movie

    def test_get_movie_raises_when_missing(self, fake_repos) -> None:
        service = self._service(fake_repos)

        with pytest.raises(MovieNotFoundError):
            service.get_movie(99)

    def test_create_movie_persists_movie_and_watch_events(self, fake_repos) -> None:
        fake_repos.make_user(user_id=1)
        fake_repos.make_user(user_id=2)
        _seed_external_movie(fake_repos)
        service = self._service(fake_repos)

        movie = asyncio.run(
            service.create_movie(
                CreateMovieDTO(title="Argo", year=2012, watched_by=[2])
            )
        )

        assert movie.id > 0
        assert movie.title == "Argo"
        assert movie.genre == "Drama, Thriller"
        assert len(fake_repos.movies.movies) == 1
        assert len(fake_repos.watch_events.watch_events) == 1
        watch_event = fake_repos.watch_events.watch_events[0]
        assert watch_event.movie_id == movie.id
        assert watch_event.user_id == 2

    def test_create_movie_maps_na_to_none(self, fake_repos) -> None:
        fake_repos.make_user(user_id=1)
        _seed_external_movie(fake_repos)
        service = self._service(fake_repos)

        movie = asyncio.run(
            service.create_movie(CreateMovieDTO(title="Argo", year=2012))
        )

        assert movie.runtime is None
        assert movie.plot is None
        assert movie.poster_url is None

    def test_create_movie_maps_omdb_ratings(self, fake_repos) -> None:
        fake_repos.make_user(user_id=1)
        _seed_external_movie(fake_repos)
        service = self._service(fake_repos)

        movie = asyncio.run(
            service.create_movie(CreateMovieDTO(title="Argo", year=2012))
        )

        assert movie.imdb_rating == "7.5/10"
        assert movie.rotten_tomatoes_rating == "90%"
        assert movie.metacritic_rating == "72/100"

    def test_create_movie_maps_missing_ratings_to_none(self, fake_repos) -> None:
        fake_repos.make_user(user_id=1)
        _seed_external_movie(fake_repos)
        fake_repos.external_api.movies[("argo", 2012)].pop("Ratings")
        service = self._service(fake_repos)

        movie = asyncio.run(
            service.create_movie(CreateMovieDTO(title="Argo", year=2012))
        )

        assert movie.imdb_rating is None
        assert movie.rotten_tomatoes_rating is None
        assert movie.metacritic_rating is None

    def test_create_movie_maps_na_ratings_to_none(self, fake_repos) -> None:
        fake_repos.make_user(user_id=1)
        _seed_external_movie(fake_repos)
        fake_repos.external_api.movies[("argo", 2012)]["Ratings"] = [
            {"Source": "Internet Movie Database", "Value": "N/A"},
            {"Source": "Rotten Tomatoes", "Value": "90%"},
        ]
        service = self._service(fake_repos)

        movie = asyncio.run(
            service.create_movie(CreateMovieDTO(title="Argo", year=2012))
        )

        assert movie.imdb_rating is None
        assert movie.rotten_tomatoes_rating == "90%"
        assert movie.metacritic_rating is None

    def test_create_movie_prefers_dto_genre(self, fake_repos) -> None:
        fake_repos.make_user(user_id=1)
        _seed_external_movie(fake_repos)
        service = self._service(fake_repos)

        movie = asyncio.run(
            service.create_movie(
                CreateMovieDTO(title="Argo", year=2012, genre="Documentary")
            )
        )

        assert movie.genre == "Documentary"

    def test_create_movie_rejects_duplicate_title(self, fake_repos) -> None:
        fake_repos.make_user(user_id=1)
        fake_repos.make_movie(movie_id=1, title="Argo")
        _seed_external_movie(fake_repos)
        service = self._service(fake_repos)

        with pytest.raises(MovieAlreadyExistsError):
            asyncio.run(
                service.create_movie(
                    CreateMovieDTO(title=" argo ", year=2012, watched_by=[])
                )
            )

        assert len(fake_repos.movies.movies) == 1
        assert fake_repos.watch_events.watch_events == []

    def test_create_movie_rejects_unknown_watcher_without_persisting(
        self, fake_repos
    ) -> None:
        fake_repos.make_user(user_id=1)
        _seed_external_movie(fake_repos)
        service = self._service(fake_repos)

        with pytest.raises(UserNotFoundError):
            asyncio.run(
                service.create_movie(
                    CreateMovieDTO(title="Argo", year=2012, watched_by=[99])
                )
            )

        assert fake_repos.movies.movies == []
        assert fake_repos.watch_events.watch_events == []

    def test_update_movie_changes_fields_and_saves(self, fake_repos) -> None:
        fake_repos.make_movie(movie_id=1, title="Argo", year=2012)
        service = self._service(fake_repos)

        movie = service.update_movie(1, UpdateMovieDTO(title="Argo 2", year=2013))

        assert movie.title == "Argo 2"
        assert movie.year == 2013
        assert fake_repos.movies.movies[0].title == "Argo 2"

    def test_update_movie_clears_runtime_when_none_is_provided(
        self, fake_repos
    ) -> None:
        fake_repos.make_movie(movie_id=1, title="Argo", year=2012, runtime="120 min")
        service = self._service(fake_repos)

        movie = service.update_movie(1, UpdateMovieDTO(runtime=None))

        assert movie.runtime is None

    def test_update_movie_keeps_runtime_when_it_is_not_provided(
        self, fake_repos
    ) -> None:
        fake_repos.make_movie(movie_id=1, title="Argo", year=2012, runtime="120 min")
        service = self._service(fake_repos)

        movie = service.update_movie(1, UpdateMovieDTO(title="Argo 2"))

        assert movie.runtime == "120 min"

    def test_update_movie_changes_ratings(self, fake_repos) -> None:
        fake_repos.make_movie(movie_id=1, title="Argo", year=2012)
        service = self._service(fake_repos)

        movie = service.update_movie(
            1,
            UpdateMovieDTO(
                imdb_rating="7.5/10",
                rotten_tomatoes_rating="90%",
                metacritic_rating="72/100",
            ),
        )

        assert movie.imdb_rating == "7.5/10"
        assert movie.rotten_tomatoes_rating == "90%"
        assert movie.metacritic_rating == "72/100"
        assert fake_repos.movies.movies[0].imdb_rating == "7.5/10"

    def test_update_movie_keeps_ratings_when_not_provided(self, fake_repos) -> None:
        fake_repos.make_movie(
            movie_id=1,
            title="Argo",
            year=2012,
            imdb_rating="7.5/10",
            rotten_tomatoes_rating="90%",
            metacritic_rating="72/100",
        )
        service = self._service(fake_repos)

        movie = service.update_movie(1, UpdateMovieDTO(title="Argo 2"))

        assert movie.imdb_rating == "7.5/10"
        assert movie.rotten_tomatoes_rating == "90%"
        assert movie.metacritic_rating == "72/100"

    def test_update_movie_raises_when_missing(self, fake_repos) -> None:
        service = self._service(fake_repos)

        with pytest.raises(MovieNotFoundError):
            service.update_movie(99, UpdateMovieDTO(title="Argo"))

    def test_delete_movie_removes_movie_and_its_watch_events(self, fake_repos) -> None:
        fake_repos.make_movie(movie_id=1, title="Argo")
        fake_repos.make_movie(movie_id=2, title="Heat")
        fake_repos.make_watch_event(movie_id=1, user_id=1)
        other_event = fake_repos.make_watch_event(movie_id=2, user_id=1)
        service = self._service(fake_repos)

        service.delete_movie(1)

        assert [movie.id for movie in fake_repos.movies.movies] == [2]
        assert fake_repos.watch_events.watch_events == [other_event]

    def test_delete_movie_raises_when_missing(self, fake_repos) -> None:
        fake_repos.make_movie(movie_id=2, title="Heat")
        service = self._service(fake_repos)

        with pytest.raises(MovieNotFoundError):
            service.delete_movie(99)

    def test_search_by_title_returns_all_matches(self, fake_repos) -> None:
        fake_repos.make_movie(movie_id=1, title="Matrix", year=1999)
        fake_repos.make_movie(movie_id=2, title="Matrix Reloaded", year=2003)
        fake_repos.make_movie(movie_id=3, title="Heat", year=1995)
        service = self._service(fake_repos)

        movies = service.search_by_title("matrix")

        assert [movie.title for movie in movies] == ["Matrix", "Matrix Reloaded"]

    def test_search_by_title_raises_when_missing(self, fake_repos) -> None:
        fake_repos.make_movie(movie_id=1, title="Argo")
        service = self._service(fake_repos)

        with pytest.raises(MovieNotFoundError):
            service.search_by_title("inexistente")
