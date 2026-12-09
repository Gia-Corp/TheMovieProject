from fastapi import APIRouter, Depends, Path, Body
from typing import Optional
from src.application.dtos import (
    CreateWatchEventDTO,
    DetailWatchEventDTO,
    UserSummaryDTO,
)
from src.application.services import WatchEventService
from src.dependencies import (
    get_watch_event_service,
    get_current_user,
)
from src.domain import User

watch_events_controller = APIRouter(
    prefix="/api",
    tags=["Watch Events"],
)


@watch_events_controller.get("/watch-events")
async def get_watch_events(
    movie_id: Optional[int] = None,
    user_id: Optional[int] = None,
    watch_event_service: WatchEventService = Depends(get_watch_event_service),
):
    if movie_id:
        return watch_event_service.get_watch_events(movie_id=movie_id)

    if user_id:
        return watch_event_service.get_watch_events(user_id=user_id)

    return watch_event_service.get_watch_events()


@watch_events_controller.post("/watch-events")
async def create_watch_event(
    watch_event_dto: CreateWatchEventDTO = None,
    watch_event_service: WatchEventService = Depends(get_watch_event_service),
    current_user: User = Depends(get_current_user),
):
    return watch_event_service.create_watch_event(
        watch_event_dto.movie_id, watch_event_dto.user_id
    )


@watch_events_controller.put("/movies/{movie_id}/watch-events")
async def update_watch_events_from_movie(
    movie_id: int = Path(
        ..., gt=0, description="El ID de la película debe ser mayor a 0"
    ),
    user_ids: list[int] = Body(...),
    watch_event_service: WatchEventService = Depends(get_watch_event_service),
    current_user: User = Depends(get_current_user),
):
    watch_events, users_dict = watch_event_service.update_watch_events_from_movie(
        movie_id, user_ids
    )

    return [
        DetailWatchEventDTO(
            id=w.id,
            watched_at=w.watched_at,
            user=UserSummaryDTO.model_validate(users_dict[w.user_id]),
        )
        for w in watch_events
    ]


@watch_events_controller.delete("/watch-events/{watch_event_id}")
async def delete_watch_event(
    watch_event_id: int = Path(
        ..., gt=0, description="El ID del watch event debe ser mayor a 0"
    ),
    watch_event_service: WatchEventService = Depends(get_watch_event_service),
    current_user: User = Depends(get_current_user),
):
    watch_event_service.delete_watch_event(watch_event_id)
