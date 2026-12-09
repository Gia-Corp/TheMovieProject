from fastapi import APIRouter, Body, Depends, Path

from src.application.dtos import (
    MovieWatchedDTO,
    MovieWatchedItemDTO,
    MovieWatchedSuccessDTO,
    UpdateMoviesWatchedResponseDTO,
    UserDetailDTO,
    UserWatchedMoviesResponseDTO,
    WatchedMoviesMetadataDTO,
)
from src.application.services import UserService
from src.dependencies import get_current_user, get_user_service
from src.domain import User

users_controller = APIRouter(
    prefix="/api",
    tags=["Users"],
)


@users_controller.get("/users/{user_id}", response_model=UserDetailDTO)
async def get_user(
    user_id: int = Path(..., gt=0, description="El ID del usuario debe ser mayor a 0"),
    user_service: UserService = Depends(get_user_service),
    current_user: User = Depends(get_current_user),
):
    return user_service.get_user(user_id, current_user.id)


@users_controller.get(
    "/users/me/watched-movies",
    response_model=UserWatchedMoviesResponseDTO,
)
async def get_my_watched_movies(
    user_service: UserService = Depends(get_user_service),
    current_user: User = Depends(get_current_user),
):
    user_id = current_user.id
    watch_events, movies_by_id = user_service.get_my_watched_movies(user_id)

    watched_movies = [
        MovieWatchedDTO(
            movie_id=event.movie_id,
            title=movies_by_id[event.movie_id].title,
            year=movies_by_id[event.movie_id].year,
            poster_url=movies_by_id[event.movie_id].poster_url,
            watched_at=event.watched_at,
        )
        for event in watch_events
        if event.movie_id in movies_by_id
    ]

    return UserWatchedMoviesResponseDTO(
        metadata=WatchedMoviesMetadataDTO(
            movie_count=len(movies_by_id),
            movies_watched=len(watched_movies),
        ),
        movies=watched_movies,
    )


@users_controller.patch(
    "/users/me/watched-movies",
    response_model=UpdateMoviesWatchedResponseDTO,
)
async def update_my_watched_movies(
    items: list[MovieWatchedItemDTO] = Body(..., min_length=1, max_length=100),
    user_service: UserService = Depends(get_user_service),
    current_user: User = Depends(get_current_user),
):
    user_id = current_user.id
    valid_items, errors, watch_event_id_by_movie_id = (
        user_service.update_my_watched_movies(user_id, items)
    )

    success = [
        MovieWatchedSuccessDTO(
            movie_id=movie.id,
            title=movie.title,
            watched=item.watched,
            watch_event_id=(
                watch_event_id_by_movie_id.get(movie.id) if item.watched else None
            ),
        )
        for item, movie in valid_items
    ]

    return UpdateMoviesWatchedResponseDTO(success=success, errors=errors)
