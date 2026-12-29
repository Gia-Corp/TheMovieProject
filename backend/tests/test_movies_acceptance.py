from fastapi.testclient import TestClient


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


class TestMoviesAcceptance:
    def test_create_movie_persists_movie_and_watch_events(
        self, client: TestClient, auth_headers, fake_repos
    ) -> None:
        fake_repos.make_user(user_id=1, email="tester@example.com")
        fake_repos.make_user(user_id=2, nickname="viewer", email="viewer@example.com")
        _seed_external_movie(fake_repos)

        response = client.post(
            "/api/movies",
            json={"title": "Argo", "year": 2012, "watched_by": [2]},
            headers=auth_headers(1),
        )

        assert response.status_code == 200
        body = response.json()
        assert body["title"] == "Argo"
        assert body["director"] == "Ben Affleck"
        assert body["year"] == 2012
        assert body["runtime"] is None
        assert body["plot"] is None
        assert body["poster_url"] is None
        assert body["genre"] == "Drama, Thriller"
        assert body["imdb_rating"] == "7.5/10"
        assert body["rotten_tomatoes_rating"] == "90%"
        assert body["metacritic_rating"] == "72/100"

        assert len(fake_repos.movies.movies) == 1
        movie = fake_repos.movies.movies[0]
        assert body["id"] == movie.id
        assert len(fake_repos.watch_events.watch_events) == 1
        watch_event = fake_repos.watch_events.watch_events[0]
        assert watch_event.movie_id == movie.id
        assert watch_event.user_id == 2

    def test_get_movies_includes_genre(self, client: TestClient, fake_repos) -> None:
        fake_repos.make_movie(
            movie_id=1, title="Argo", genre="Drama, Thriller", poster_url="argo.png"
        )

        response = client.get("/api/movies?page=1&size=10")

        assert response.status_code == 200
        movie = response.json()["movies"][0]
        assert movie["title"] == "Argo"
        assert movie["genre"] == "Drama, Thriller"

    def test_get_movie_detail_includes_ratings(
        self, client: TestClient, fake_repos
    ) -> None:
        fake_repos.make_movie(
            movie_id=1,
            title="Argo",
            imdb_rating="7.5/10",
            rotten_tomatoes_rating="90%",
            metacritic_rating="72/100",
        )

        response = client.get("/api/movies/1")

        assert response.status_code == 200
        body = response.json()
        assert body["imdb_rating"] == "7.5/10"
        assert body["rotten_tomatoes_rating"] == "90%"
        assert body["metacritic_rating"] == "72/100"

    def test_get_movies_list_does_not_include_ratings(
        self, client: TestClient, fake_repos
    ) -> None:
        fake_repos.make_movie(
            movie_id=1,
            title="Argo",
            imdb_rating="7.5/10",
            rotten_tomatoes_rating="90%",
            metacritic_rating="72/100",
        )

        response = client.get("/api/movies?page=1&size=10")

        assert response.status_code == 200
        movie = response.json()["movies"][0]
        assert "imdb_rating" not in movie
        assert "rotten_tomatoes_rating" not in movie
        assert "metacritic_rating" not in movie

    def test_get_movies_includes_watcher_user_ids(
        self, client: TestClient, fake_repos
    ) -> None:
        fake_repos.make_user(user_id=1)
        fake_repos.make_user(user_id=2)
        fake_repos.make_user(user_id=3)
        fake_repos.make_movie(movie_id=1, title="Argo")
        fake_repos.make_movie(movie_id=2, title="Heat")
        fake_repos.make_watch_event(movie_id=1, user_id=1)
        fake_repos.make_watch_event(movie_id=1, user_id=3)

        response = client.get("/api/movies?page=1&size=10")

        assert response.status_code == 200
        movies = {movie["title"]: movie for movie in response.json()["movies"]}
        assert movies["Argo"]["watched_by"]["watcher_users"] == 2
        assert movies["Argo"]["watched_by"]["total_users"] == 3
        assert set(movies["Argo"]["watched_by"]["watcher_user_ids"]) == {1, 3}
        assert movies["Heat"]["watched_by"]["watcher_user_ids"] == []

    def test_get_movies_filters_by_director(
        self, client: TestClient, fake_repos
    ) -> None:
        fake_repos.make_movie(
            movie_id=1, title="Argo", director="Ben Affleck", year=2012
        )
        fake_repos.make_movie(
            movie_id=2, title="Heat", director="Michael Mann", year=1995
        )

        response = client.get("/api/movies?page=1&size=10&director=affleck")

        assert response.status_code == 200
        body = response.json()
        assert [movie["title"] for movie in body["movies"]] == ["Argo"]

    def test_get_movies_filters_by_year(self, client: TestClient, fake_repos) -> None:
        fake_repos.make_movie(movie_id=1, title="Argo", year=2012)
        fake_repos.make_movie(movie_id=2, title="Heat", year=1995)

        response = client.get("/api/movies?page=1&size=10&year=1995")

        assert response.status_code == 200
        body = response.json()
        assert [movie["title"] for movie in body["movies"]] == ["Heat"]

    def test_get_movies_filters_by_genre(self, client: TestClient, fake_repos) -> None:
        fake_repos.make_movie(movie_id=1, title="Argo", genre="Drama, Thriller")
        fake_repos.make_movie(movie_id=2, title="Cars", genre="Animation")

        response = client.get("/api/movies?page=1&size=10&genre=thriller")

        assert response.status_code == 200
        body = response.json()
        assert [movie["title"] for movie in body["movies"]] == ["Argo"]

    def test_get_movies_filters_combining_criteria(
        self, client: TestClient, fake_repos
    ) -> None:
        fake_repos.make_movie(
            movie_id=1,
            title="Argo",
            director="Ben Affleck",
            year=2012,
            genre="Drama, Thriller",
        )
        fake_repos.make_movie(
            movie_id=2,
            title="The Town",
            director="Ben Affleck",
            year=2010,
            genre="Crime, Drama",
        )
        fake_repos.make_movie(
            movie_id=3,
            title="Heat",
            director="Michael Mann",
            year=1995,
            genre="Crime, Drama",
        )

        response = client.get("/api/movies?page=1&size=10&director=affleck&genre=drama")

        assert response.status_code == 200
        body = response.json()
        assert [movie["title"] for movie in body["movies"]] == ["Argo", "The Town"]

    def test_get_movies_respects_pagination_after_filtering(
        self, client: TestClient, fake_repos
    ) -> None:
        for movie_id in range(1, 6):
            fake_repos.make_movie(
                movie_id=movie_id,
                title=f"Movie {movie_id}",
                director="Ben Affleck",
            )

        response = client.get("/api/movies?page=2&size=2&director=affleck")

        assert response.status_code == 200
        body = response.json()
        assert [movie["title"] for movie in body["movies"]] == ["Movie 3", "Movie 4"]
        assert body["metadata"]["page_count"] == 3
        assert body["metadata"]["movie_count"] == 5

    def test_get_movies_returns_404_when_filter_matches_nothing(
        self, client: TestClient, fake_repos
    ) -> None:
        fake_repos.make_movie(movie_id=1, title="Argo", director="Ben Affleck")

        response = client.get("/api/movies?page=1&size=10&director=nolan")

        assert response.status_code == 404
        assert response.json()["message"] == "No movies found"

    def test_create_movie_rejects_duplicate_title(
        self, client: TestClient, auth_headers, fake_repos
    ) -> None:
        fake_repos.make_user(user_id=1)
        fake_repos.make_movie(movie_id=4, title="Argo")

        response = client.post(
            "/api/movies",
            json={"title": " argo ", "year": 2012, "watched_by": []},
            headers=auth_headers(1),
        )

        assert response.status_code == 409
        assert response.json()["message"] == "Movie already exists"
        assert len(fake_repos.movies.movies) == 1
        assert fake_repos.watch_events.watch_events == []

    def test_create_movie_rejects_unknown_watcher_without_persisting(
        self, client: TestClient, auth_headers, fake_repos
    ) -> None:
        fake_repos.make_user(user_id=1)
        _seed_external_movie(fake_repos)

        response = client.post(
            "/api/movies",
            json={"title": "Argo", "year": 2012, "watched_by": [99]},
            headers=auth_headers(1),
        )

        assert response.status_code == 404
        assert response.json()["message"] == "User not found"
        assert fake_repos.movies.movies == []
        assert fake_repos.watch_events.watch_events == []

    def test_create_movie_requires_authentication(
        self, client: TestClient, fake_repos
    ) -> None:
        _seed_external_movie(fake_repos)

        response = client.post(
            "/api/movies",
            json={"title": "Argo", "year": 2012, "watched_by": []},
        )

        assert response.status_code == 401
        assert fake_repos.movies.movies == []

    def test_delete_movie_removes_its_watch_events(
        self, client: TestClient, auth_headers, fake_repos
    ) -> None:
        fake_repos.make_user(user_id=1)
        fake_repos.make_movie(movie_id=1, title="Argo")
        fake_repos.make_movie(movie_id=2, title="Heat")
        fake_repos.make_watch_event(movie_id=1, user_id=1)
        other_event = fake_repos.make_watch_event(movie_id=2, user_id=1)

        response = client.delete("/api/movies/1", headers=auth_headers(1))

        assert response.status_code == 200
        assert [movie.id for movie in fake_repos.movies.movies] == [2]
        assert fake_repos.watch_events.watch_events == [other_event]

    def test_delete_movie_rejects_unknown_id(
        self, client: TestClient, auth_headers, fake_repos
    ) -> None:
        fake_repos.make_user(user_id=1)
        fake_repos.make_movie(movie_id=2, title="Heat")
        event = fake_repos.make_watch_event(movie_id=2, user_id=1)

        response = client.delete("/api/movies/99", headers=auth_headers(1))

        assert response.status_code == 404
        assert response.json()["message"] == "No movies found"
        assert fake_repos.watch_events.watch_events == [event]

    def test_delete_movie_rejects_non_positive_id(
        self, client: TestClient, auth_headers, fake_repos
    ) -> None:
        fake_repos.make_user(user_id=1)

        response = client.delete("/api/movies/0", headers=auth_headers(1))

        assert response.status_code == 422
        assert "message" in response.json()

    def test_delete_movie_requires_authentication(
        self, client: TestClient, fake_repos
    ) -> None:
        fake_repos.make_movie(movie_id=1, title="Argo")

        response = client.delete("/api/movies/1")

        assert response.status_code == 401
        assert len(fake_repos.movies.movies) == 1
