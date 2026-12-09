from datetime import datetime

import pytest

from src.application.dtos import MovieWatchedItemDTO
from src.application.services import UserService
from src.infra import NotOwnUserError, UserNotFoundError


class TestUserService:
    def _service(self, fake_repos) -> UserService:
        return UserService(
            fake_repos.users,
            fake_repos.movies,
            fake_repos.watch_events,
        )

    def test_get_user_returns_own_profile(self, fake_repos) -> None:
        fake_repos.make_user(user_id=1, nickname="tester")
        service = self._service(fake_repos)

        user = service.get_user(1, 1)

        assert user.id == 1
        assert user.nickname == "tester"

    def test_get_user_rejects_other_user(self, fake_repos) -> None:
        fake_repos.make_user(user_id=1)
        service = self._service(fake_repos)

        with pytest.raises(NotOwnUserError):
            service.get_user(1, 2)

    def test_get_user_raises_when_missing(self, fake_repos) -> None:
        service = self._service(fake_repos)

        with pytest.raises(UserNotFoundError):
            service.get_user(99, 99)

    def test_get_my_watched_movies_orders_by_watched_at_descending(
        self, fake_repos
    ) -> None:
        fake_repos.make_user(user_id=1)
        fake_repos.make_movie(movie_id=1, title="Argo")
        fake_repos.make_movie(movie_id=2, title="Heat")
        older = fake_repos.make_watch_event(movie_id=1, user_id=1)
        older.watched_at = datetime(2020, 1, 1, 10, 0, 0)
        newer = fake_repos.make_watch_event(movie_id=2, user_id=1)
        newer.watched_at = datetime(2024, 6, 1, 10, 0, 0)
        service = self._service(fake_repos)

        watch_events, movies_by_id = service.get_my_watched_movies(1)

        assert [event.movie_id for event in watch_events] == [2, 1]
        assert set(movies_by_id) == {1, 2}

    def test_update_marks_movie_as_watched_by_id(self, fake_repos) -> None:
        fake_repos.make_user(user_id=1)
        fake_repos.make_movie(movie_id=1, title="Argo")
        service = self._service(fake_repos)

        valid_items, errors, id_by_movie_id = service.update_my_watched_movies(
            1, [MovieWatchedItemDTO(movie_id=1, watched=True)]
        )

        assert [movie.id for _, movie in valid_items] == [1]
        assert errors == []
        assert len(fake_repos.watch_events.watch_events) == 1
        watch_event = fake_repos.watch_events.watch_events[0]
        assert watch_event.movie_id == 1
        assert watch_event.user_id == 1
        assert id_by_movie_id[1] == watch_event.id

    def test_update_marks_movie_as_not_watched_removes_event(self, fake_repos) -> None:
        fake_repos.make_user(user_id=1)
        fake_repos.make_movie(movie_id=1, title="Argo")
        fake_repos.make_watch_event(movie_id=1, user_id=1)
        service = self._service(fake_repos)

        valid_items, errors, _ = service.update_my_watched_movies(
            1, [MovieWatchedItemDTO(title="Argo", watched=False)]
        )

        assert [movie.id for _, movie in valid_items] == [1]
        assert errors == []
        assert fake_repos.watch_events.watch_events == []

    def test_update_resolves_exact_title_case_insensitive(self, fake_repos) -> None:
        fake_repos.make_user(user_id=1)
        fake_repos.make_movie(movie_id=1, title="Casino")
        fake_repos.make_movie(movie_id=2, title="Casino Royale")
        service = self._service(fake_repos)

        valid_items, errors, _ = service.update_my_watched_movies(
            1, [MovieWatchedItemDTO(title="casino", watched=True)]
        )

        assert [movie.id for _, movie in valid_items] == [1]
        assert errors == []

    def test_update_resolves_single_substring_match(self, fake_repos) -> None:
        fake_repos.make_user(user_id=1)
        fake_repos.make_movie(movie_id=1, title="Casino Royale")
        service = self._service(fake_repos)

        valid_items, errors, _ = service.update_my_watched_movies(
            1, [MovieWatchedItemDTO(title="casino", watched=True)]
        )

        assert [movie.id for _, movie in valid_items] == [1]
        assert errors == []

    def test_update_returns_ambiguous_title_error(self, fake_repos) -> None:
        fake_repos.make_user(user_id=1)
        fake_repos.make_movie(movie_id=1, title="The Matrix")
        fake_repos.make_movie(movie_id=2, title="The Matrix Reloaded")
        service = self._service(fake_repos)

        valid_items, errors, _ = service.update_my_watched_movies(
            1, [MovieWatchedItemDTO(title="matrix", watched=True)]
        )

        assert valid_items == []
        assert len(errors) == 1
        assert errors[0].error.startswith("ambiguous_title:")
        assert set(errors[0].matches) == {"The Matrix", "The Matrix Reloaded"}

    def test_update_returns_movie_not_found_error(self, fake_repos) -> None:
        fake_repos.make_user(user_id=1)
        service = self._service(fake_repos)

        valid_items, errors, _ = service.update_my_watched_movies(
            1, [MovieWatchedItemDTO(title="Inexistente", watched=True)]
        )

        assert valid_items == []
        assert len(errors) == 1
        assert errors[0].error.startswith("movie_not_found:")

    def test_update_movie_id_takes_priority_over_title(self, fake_repos) -> None:
        fake_repos.make_user(user_id=1)
        fake_repos.make_movie(movie_id=1, title="Argo")
        fake_repos.make_movie(movie_id=2, title="X-Men")
        service = self._service(fake_repos)

        valid_items, errors, _ = service.update_my_watched_movies(
            1, [MovieWatchedItemDTO(movie_id=1, title="x-men", watched=True)]
        )

        assert [movie.id for _, movie in valid_items] == [1]
        assert errors == []

    def test_update_unknown_movie_id_does_not_fall_back_to_title(
        self, fake_repos
    ) -> None:
        fake_repos.make_user(user_id=1)
        fake_repos.make_movie(movie_id=1, title="Argo")
        service = self._service(fake_repos)

        valid_items, errors, _ = service.update_my_watched_movies(
            1, [MovieWatchedItemDTO(movie_id=999, title="Argo", watched=True)]
        )

        assert valid_items == []
        assert len(errors) == 1
        assert errors[0].error.startswith("movie_not_found:")
