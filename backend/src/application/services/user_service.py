from src.application.dtos import MovieWatchedErrorDTO, MovieWatchedItemDTO
from src.domain import Movie, User, WatchEvent
from src.infra import (
    GoogleSheetsMovieRepository,
    GoogleSheetsUserRepository,
    GoogleSheetsWatchEventRepository,
    NotOwnUserError,
)


class UserService:
    def __init__(
        self,
        user_repo: GoogleSheetsUserRepository,
        movie_repo: GoogleSheetsMovieRepository,
        watch_event_repo: GoogleSheetsWatchEventRepository,
    ):
        self._user_repo = user_repo
        self._movie_repo = movie_repo
        self._watch_event_repo = watch_event_repo

    # 1 CALL
    def get_user(self, user_id: int, current_user_id: int) -> User:
        if current_user_id != user_id:
            raise NotOwnUserError()
        return self._user_repo.get_by_id(user_id)  # 1 CALL

    # 2 CALLS
    def get_my_watched_movies(
        self, user_id: int
    ) -> tuple[list[WatchEvent], dict[int, Movie]]:
        watch_events = sorted(
            self._watch_event_repo.get_all_by_user_id(user_id),  # 1 CALL
            key=lambda event: event.watched_at,
            reverse=True,
        )
        movies = self._movie_repo.get_all()  # 1 CALL
        movies_by_id = {movie.id: movie for movie in movies}
        return watch_events, movies_by_id

    # MIN = 1 CALL, MAX = 7 CALLS
    def update_my_watched_movies(
        self, user_id: int, items: list[MovieWatchedItemDTO]
    ) -> tuple[
        list[tuple[MovieWatchedItemDTO, Movie]],
        list[MovieWatchedErrorDTO],
        dict[int, int],
    ]:
        all_movies = self._movie_repo.get_all()  # 1 CALL
        movies_by_id = {movie.id: movie for movie in all_movies}

        valid_items: list[tuple[MovieWatchedItemDTO, Movie]] = []
        errors: list[MovieWatchedErrorDTO] = []

        for item in items:
            movie = None

            if item.movie_id is not None:
                # movie_id tiene prioridad sobre title
                movie = movies_by_id.get(item.movie_id)
                if movie is None:
                    errors.append(
                        MovieWatchedErrorDTO(
                            movie_id=item.movie_id,
                            title=item.title or "",
                            watched=item.watched,
                            error=f"movie_not_found: no movie with id {item.movie_id}",
                        )
                    )
                    continue
            else:
                # Priorizar coincidencia exacta (case-insensitive, trimeado)
                pattern = (item.title or "").strip().lower()
                exact_matches = [
                    m for m in all_movies if m.title.strip().lower() == pattern
                ]

                if len(exact_matches) > 1:
                    errors.append(
                        MovieWatchedErrorDTO(
                            title=item.title or "",
                            watched=item.watched,
                            error=(
                                f"ambiguous_title: {len(exact_matches)} movies match "
                                f"'{item.title}'"
                            ),
                            matches=[m.title for m in exact_matches[:20]],
                        )
                    )
                    continue

                if len(exact_matches) == 1:
                    movie = exact_matches[0]
                else:
                    # Sin coincidencia exacta, buscar por substring
                    substring_matches = [
                        m for m in all_movies if pattern in m.title.strip().lower()
                    ]
                    if not substring_matches:
                        errors.append(
                            MovieWatchedErrorDTO(
                                title=item.title or "",
                                watched=item.watched,
                                error=(
                                    f"movie_not_found: no movie matches '{item.title}'"
                                ),
                            )
                        )
                        continue
                    if len(substring_matches) > 1:
                        errors.append(
                            MovieWatchedErrorDTO(
                                title=item.title or "",
                                watched=item.watched,
                                error=(
                                    f"ambiguous_title: {len(substring_matches)} movies "
                                    f"match '{item.title}'"
                                ),
                                matches=[m.title for m in substring_matches[:20]],
                            )
                        )
                        continue
                    movie = substring_matches[0]

            valid_items.append((item, movie))

        current_events = self._watch_event_repo.get_all_by_user_id(user_id)  # 1 CALL
        watched_movie_ids = {event.movie_id for event in current_events}

        to_add = [
            WatchEvent(movie_id=movie.id, user_id=user_id)
            for item, movie in valid_items
            if item.watched and movie.id not in watched_movie_ids
        ]
        to_remove = [
            movie.id
            for item, movie in valid_items
            if not item.watched and movie.id in watched_movie_ids
        ]

        if to_add:
            self._watch_event_repo.add_many(to_add)  # 2 CALLS

        if to_remove:
            self._watch_event_repo.delete_by_user_and_movie_ids(
                user_id, to_remove
            )  # 2 CALLS

        watch_event_id_by_movie_id = {
            event.movie_id: event.id for event in current_events
        }
        for event in to_add:
            watch_event_id_by_movie_id[event.movie_id] = event.id

        return valid_items, errors, watch_event_id_by_movie_id
