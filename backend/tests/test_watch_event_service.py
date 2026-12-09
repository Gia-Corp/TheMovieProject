import pytest

from src.application.services import WatchEventService
from src.infra import (
    MovieNotFoundError,
    UserNotFoundError,
    WatchEventNotFoundError,
)


class TestWatchEventService:
    def _service(self, fake_repos) -> WatchEventService:
        return WatchEventService(
            fake_repos.movies,
            fake_repos.users,
            fake_repos.watch_events,
        )

    def test_get_watch_events_filters_by_movie(self, fake_repos) -> None:
        fake_repos.make_watch_event(movie_id=1, user_id=1)
        fake_repos.make_watch_event(movie_id=1, user_id=2)
        fake_repos.make_watch_event(movie_id=2, user_id=1)
        service = self._service(fake_repos)

        watch_events = service.get_watch_events(movie_id=1)

        assert [event.movie_id for event in watch_events] == [1, 1]

    def test_get_watch_events_filters_by_user(self, fake_repos) -> None:
        fake_repos.make_watch_event(movie_id=1, user_id=1)
        fake_repos.make_watch_event(movie_id=2, user_id=1)
        fake_repos.make_watch_event(movie_id=1, user_id=2)
        service = self._service(fake_repos)

        watch_events = service.get_watch_events(user_id=1)

        assert [event.user_id for event in watch_events] == [1, 1]

    def test_get_watch_events_returns_all_without_filters(self, fake_repos) -> None:
        fake_repos.make_watch_event(movie_id=1, user_id=1)
        fake_repos.make_watch_event(movie_id=2, user_id=2)
        service = self._service(fake_repos)

        watch_events = service.get_watch_events()

        assert len(watch_events) == 2

    def test_create_watch_event_persists_entity(self, fake_repos) -> None:
        fake_repos.make_movie(movie_id=1)
        fake_repos.make_user(user_id=1)
        service = self._service(fake_repos)

        watch_event = service.create_watch_event(movie_id=1, user_id=1)

        assert watch_event.movie_id == 1
        assert watch_event.user_id == 1
        assert watch_event.id is not None
        assert fake_repos.watch_events.watch_events == [watch_event]

    def test_create_watch_event_raises_when_movie_missing(self, fake_repos) -> None:
        fake_repos.make_user(user_id=1)
        service = self._service(fake_repos)

        with pytest.raises(MovieNotFoundError):
            service.create_watch_event(movie_id=99, user_id=1)

        assert fake_repos.watch_events.watch_events == []

    def test_create_watch_event_raises_when_user_missing(self, fake_repos) -> None:
        fake_repos.make_movie(movie_id=1)
        service = self._service(fake_repos)

        with pytest.raises(UserNotFoundError):
            service.create_watch_event(movie_id=1, user_id=99)

        assert fake_repos.watch_events.watch_events == []

    def test_update_adds_missing_watchers(self, fake_repos) -> None:
        fake_repos.make_user(user_id=1)
        fake_repos.make_user(user_id=2)
        fake_repos.make_movie(movie_id=1)
        service = self._service(fake_repos)

        watch_events, users_dict = service.update_watch_events_from_movie(
            movie_id=1, user_ids=[1, 2]
        )

        assert {event.user_id for event in watch_events} == {1, 2}
        assert set(users_dict) == {1, 2}
        assert {event.user_id for event in fake_repos.watch_events.watch_events} == {
            1,
            2,
        }

    def test_update_removes_watchers_not_requested(self, fake_repos) -> None:
        fake_repos.make_user(user_id=1)
        fake_repos.make_user(user_id=2)
        fake_repos.make_movie(movie_id=1)
        fake_repos.make_watch_event(movie_id=1, user_id=1)
        fake_repos.make_watch_event(movie_id=1, user_id=2)
        service = self._service(fake_repos)

        watch_events, _ = service.update_watch_events_from_movie(
            movie_id=1, user_ids=[2]
        )

        assert {event.user_id for event in watch_events} == {2}
        assert {event.user_id for event in fake_repos.watch_events.watch_events} == {2}

    def test_update_raises_when_user_missing(self, fake_repos) -> None:
        fake_repos.make_user(user_id=1)
        fake_repos.make_movie(movie_id=1)
        event = fake_repos.make_watch_event(movie_id=1, user_id=1)
        service = self._service(fake_repos)

        with pytest.raises(UserNotFoundError):
            service.update_watch_events_from_movie(movie_id=1, user_ids=[1, 99])

        assert fake_repos.watch_events.watch_events == [event]

    def test_update_with_empty_list_clears_events(self, fake_repos) -> None:
        fake_repos.make_movie(movie_id=1)
        fake_repos.make_watch_event(movie_id=1, user_id=1)
        service = self._service(fake_repos)

        watch_events, users_dict = service.update_watch_events_from_movie(
            movie_id=1, user_ids=[]
        )

        assert watch_events == []
        assert users_dict == {}
        assert fake_repos.watch_events.watch_events == []

    def test_delete_watch_event_removes_entity(self, fake_repos) -> None:
        event = fake_repos.make_watch_event(movie_id=1, user_id=1)
        event.id = 5
        service = self._service(fake_repos)

        service.delete_watch_event(5)

        assert fake_repos.watch_events.watch_events == []

    def test_delete_watch_event_raises_when_missing(self, fake_repos) -> None:
        service = self._service(fake_repos)

        with pytest.raises(WatchEventNotFoundError):
            service.delete_watch_event(99)
