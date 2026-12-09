from typing import Optional

from src.domain import User, WatchEvent
from src.infra import (
    GoogleSheetsMovieRepository,
    GoogleSheetsUserRepository,
    GoogleSheetsWatchEventRepository,
    UserNotFoundError,
)


class WatchEventService:
    def __init__(
        self,
        movie_repo: GoogleSheetsMovieRepository,
        user_repo: GoogleSheetsUserRepository,
        watch_event_repo: GoogleSheetsWatchEventRepository,
    ):
        self._movie_repo = movie_repo
        self._user_repo = user_repo
        self._watch_event_repo = watch_event_repo

    # 1 CALL
    def get_watch_events(
        self, movie_id: Optional[int] = None, user_id: Optional[int] = None
    ) -> list[WatchEvent]:
        if movie_id:
            return self._watch_event_repo.get_all_by_movie_id(movie_id)  # 1 CALL

        if user_id:
            return self._watch_event_repo.get_all_by_user_id(user_id)  # 1 CALL

        return self._watch_event_repo.get_all()  # 1 CALL

    # 5 CALLS
    def create_watch_event(self, movie_id: int, user_id: int) -> WatchEvent:
        self._movie_repo.get_by_id(movie_id)  # 1 CALL
        self._user_repo.get_by_id(user_id)  # 1 CALL

        watch_event = WatchEvent(movie_id=movie_id, user_id=user_id)
        return self._watch_event_repo.add(watch_event)  # 3 CALLS

    # MIN = 3 CALLS, MAX = 7 CALLS
    def update_watch_events_from_movie(
        self, movie_id: int, user_ids: list[int]
    ) -> tuple[list[WatchEvent], dict[int, User]]:
        self._movie_repo.get_by_id(movie_id)  # 1 CALL

        if not user_ids:
            self._watch_event_repo.delete_by_movie_id(movie_id)  # 2 CALLS
            return [], {}

        users = self._user_repo.get_all()  # 1 CALL
        users_dict = {u.id: u for u in users}
        if not all(uid in users_dict for uid in user_ids):
            raise UserNotFoundError()

        watch_events = self._watch_event_repo.get_all_by_movie_id(movie_id)  # 1 CALL
        new_user_ids = set(user_ids)
        current_user_ids = {w.user_id for w in watch_events}

        if user_ids_to_add := new_user_ids.difference(current_user_ids):
            new_watch_events = [
                WatchEvent(user_id=u, movie_id=movie_id) for u in user_ids_to_add
            ]
            self._watch_event_repo.add_many(new_watch_events)  # 2 CALLS
            watch_events = [
                w for w in watch_events if w.user_id not in user_ids_to_add
            ] + new_watch_events

        if user_ids_to_delete := current_user_ids.difference(new_user_ids):
            self._watch_event_repo.delete_by_movie_and_user_ids(
                movie_id, user_ids_to_delete
            )  # 2 CALLS
            watch_events = [
                w for w in watch_events if w.user_id not in user_ids_to_delete
            ]

        return watch_events, users_dict

    # 2 CALLS
    def delete_watch_event(self, watch_event_id: int) -> None:
        self._watch_event_repo.delete(watch_event_id)  # 2 CALLS
