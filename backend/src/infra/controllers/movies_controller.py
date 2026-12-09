from fastapi import APIRouter, Query, Depends, Path
from src.application.services import MovieService
from src.application.pagination import Page, PageMetadataCalculator
from src.application.assemble import MovieSummaryAssembler, MovieDetailAssembler
from src.dependencies import (
    get_movie_service,
    get_user_repo,
    get_watch_event_repo,
    get_current_user,
)
from src.application.dtos import CreateMovieDTO, UpdateMovieDTO, GetMoviesResponseDTO
from src.infra import GoogleSheetsUserRepository, GoogleSheetsWatchEventRepository
from typing import Optional

movies_controller = APIRouter(
    prefix="/api",
    tags=["Movies"],
)


@movies_controller.get("/movies", response_model=GetMoviesResponseDTO)
async def get_movies(
    page: int = Query(..., gt=0),
    size: int = Query(..., gt=0),
    title: Optional[str] = None,
    director: Optional[str] = None,
    year: Optional[int] = None,
    genre: Optional[str] = None,
    movie_service: MovieService = Depends(get_movie_service),
    user_repo: GoogleSheetsUserRepository = Depends(get_user_repo),
    watch_event_repo: GoogleSheetsWatchEventRepository = Depends(get_watch_event_repo),
):
    page = Page(page, size)
    movies, movie_count = movie_service.get_movies(page, title, director, year, genre)

    metadata = PageMetadataCalculator().calculate(page, movie_count, "/api/movies")

    user_count = user_repo.total_users()  # 1 CALL
    watch_events = watch_event_repo.get_all_by_movies(movies)  # 1 CALL
    movies = MovieSummaryAssembler(user_count, watch_events).assemble_many(movies)

    return {"metadata": metadata, "movies": movies}


@movies_controller.get("/movies/{movie_id}")
async def get_movie(
    movie_id: int = Path(
        ..., gt=0, description="El ID de la película debe ser mayor a 0"
    ),
    movie_service: MovieService = Depends(get_movie_service),
    user_repo: GoogleSheetsUserRepository = Depends(get_user_repo),
    watch_event_repo: GoogleSheetsWatchEventRepository = Depends(get_watch_event_repo),
):
    movie = movie_service.get_movie(movie_id)  # 1 CALL
    users = user_repo.get_all()  # 1 CALL
    watch_events = watch_event_repo.get_all_by_movie_id(movie_id)  # 2 CALLS
    return MovieDetailAssembler(users, watch_events).assemble(movie)


@movies_controller.post("/movies")
async def create_movie(
    movie_dto: CreateMovieDTO,
    movie_service: MovieService = Depends(get_movie_service),
    current_user=Depends(get_current_user),
):
    return await movie_service.create_movie(movie_dto)


@movies_controller.patch("/movies/{movie_id}")
async def update_movie(
    movie_id: int = Path(
        ..., gt=0, description="El ID de la película debe ser mayor a 0"
    ),
    movie_dto: UpdateMovieDTO = None,
    movie_service: MovieService = Depends(get_movie_service),
    current_user=Depends(get_current_user),
):
    return movie_service.update_movie(movie_id, movie_dto)


@movies_controller.delete("/movies/{movie_id}")
async def delete_movie(
    movie_id: int = Path(
        ..., gt=0, description="El ID de la película debe ser mayor a 0"
    ),
    movie_service: MovieService = Depends(get_movie_service),
    current_user=Depends(get_current_user),
):
    movie_service.delete_movie(movie_id)
