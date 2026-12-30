"""
Script para poblar los puntajes de IMDB, Rotten Tomatoes y Metacritic
de las películas existentes, consultando OMDB.

Recorre todas las páginas del listado y actualiza cada película con los
ratings que OMDB devuelva. El PATCH es idempotente: las películas que ya
tienen los ratings cargados se actualizan con los mismos valores.

Uso:
    python populate_movies.py

Variables de entorno requeridas (o modificar las constantes al inicio):
    API_BASE_URL    - URL base de la API, incluyendo /api (ej: http://localhost:5000/api)
    MOVIE_API_URL   - URL base de OMDB (ej: http://www.omdbapi.com)
    MOVIE_API_KEY   - Tu API key de OMDB
    ACCESS_TOKEN    - Access token para autenticar el PATCH de cada película

Variables opcionales:
    PAGE              - Página inicial (default: 1)
    PAGE_SIZE         - Películas por página (default: 1000)
    SLEEP             - Segundos entre películas, páginas y PATCH (default: 1.0)
    TIMEOUT           - Timeout en segundos para llamadas HTTP (default: 60)
    MAX_RETRIES       - Reintentos ante HTTP 429/500/503 y errores de red (default: 3)
    RATE_LIMIT_SLEEP  - Espera base en segundos ante HTTP 429 (default: 30)
    FAILED_IDS_FILE - Archivo donde registrar los ids fallidos
                      (default: failed_movie_ids.txt)
"""

import asyncio
import httpx
import os
from src.infra import MovieNotFoundError, OMDBMovieRepository
from dotenv import load_dotenv

load_dotenv()

# ── Configuración ────────────────────────────────────────────────────────────
API_BASE_URL = os.getenv("API_BASE_URL")
OMDB_API_URL = os.getenv("MOVIE_API_URL")
OMDB_API_KEY = os.getenv("MOVIE_API_KEY")
ACCESS_TOKEN = os.getenv("ACCESS_TOKEN")
PAGE = int(os.getenv("PAGE", 1))
PAGE_SIZE = int(os.getenv("PAGE_SIZE", 1000))
SLEEP = float(os.getenv("SLEEP", 1.0))
TIMEOUT = float(os.getenv("TIMEOUT", 60))
MAX_RETRIES = int(os.getenv("MAX_RETRIES", 3))
RATE_LIMIT_SLEEP = float(os.getenv("RATE_LIMIT_SLEEP", 30))
FAILED_IDS_FILE = os.getenv("FAILED_IDS_FILE", "failed_movie_ids.txt")
# ─────────────────────────────────────────────────────────────────────────────

RETRYABLE_STATUS_CODES = {429, 500, 503}

RATINGS_SOURCES = {
    "Internet Movie Database": "imdb_rating",
    "Rotten Tomatoes": "rotten_tomatoes_rating",
    "Metacritic": "metacritic_rating",
}


def extract_omdb_fields(omdb_data: dict) -> dict:
    """Extrae los ratings de OMDB (IMDB, Rotten Tomatoes y Metacritic), ignorando 'N/A'."""
    fields = {field: None for field in RATINGS_SOURCES.values()}
    raw_ratings = omdb_data.get("Ratings")
    if not isinstance(raw_ratings, list):
        return fields

    for rating in raw_ratings:
        if not isinstance(rating, dict):
            continue
        field = RATINGS_SOURCES.get(rating.get("Source"))
        value = rating.get("Value")
        if field and value and value != "N/A":
            fields[field] = value
    return fields


async def _request_with_retries(make_request):
    """Ejecuta una request con reintentos ante errores transitorios."""
    delay = SLEEP

    for attempt in range(1, MAX_RETRIES + 1):
        try:
            response = await make_request()
        except (httpx.TimeoutException, httpx.TransportError):
            if attempt >= MAX_RETRIES:
                raise
            print("⚠️  Error de red, reintentando...")
            await asyncio.sleep(delay)
            delay *= 2
            continue

        if response.status_code in RETRYABLE_STATUS_CODES and attempt < MAX_RETRIES:
            if response.status_code == 429:
                wait = RATE_LIMIT_SLEEP * attempt
                print(f"⚠️  Cuota excedida (429), esperando {wait:.0f}s...")
            else:
                wait = delay
                print(f"⚠️  HTTP {response.status_code}, reintentando...")
            await asyncio.sleep(wait)
            delay *= 2
            continue

        response.raise_for_status()
        return response


async def fetch_movies(client):
    """Obtiene todas las películas desde PAGE hasta la última página."""
    movies = []
    page = PAGE

    while True:
        print(f"📥 Obteniendo películas (página {page}, tamaño {PAGE_SIZE})...")
        response = await _request_with_retries(
            lambda: client.get(
                f"{API_BASE_URL}/movies",
                params={"page": page, "size": PAGE_SIZE},
            )
        )
        body = response.json()
        batch = body.get("movies", [])
        movies.extend(batch)

        page_count = body.get("metadata", {}).get("page_count", 0)
        if not batch or page >= page_count:
            break

        page += 1
        await asyncio.sleep(SLEEP)

    return movies


async def patch_movie(client, movie_id, payload, headers):
    """Hace el PATCH con reintentos ante errores transitorios."""
    await _request_with_retries(
        lambda: client.patch(
            f"{API_BASE_URL}/movies/{movie_id}",
            json=payload,
            headers=headers,
        )
    )


async def populate_movies():
    if not ACCESS_TOKEN:
        print(
            "❌ Falta la variable de entorno ACCESS_TOKEN. "
            "Obtené un token con POST /auth/login y pasalo al script."
        )
        return

    omdb_repo = OMDBMovieRepository(OMDB_API_URL, OMDB_API_KEY)
    headers = {"Authorization": f"Bearer {ACCESS_TOKEN}"}

    async with httpx.AsyncClient(timeout=TIMEOUT) as client:
        try:
            movies = await fetch_movies(client)
        except httpx.HTTPStatusError as e:
            if e.response.status_code == 429:
                print(
                    "❌ Se agotó la cuota de lectura de Google Sheets (429). "
                    "Esperá un minuto y volvé a ejecutar el script."
                )
            else:
                print(f"❌ Error HTTP {e.response.status_code}: {e.response.text}")
            return
        except httpx.HTTPError as e:
            print(f"❌ Error de red: {e}")
            return

    if not movies:
        print("⚠️  No se encontraron películas. Verificá que la API esté corriendo.")
        return

    print(f"✅ {len(movies)} películas obtenidas.\n")

    results = {"updated": 0, "skipped": 0, "errors": 0}
    failed_ids = []

    for index, movie in enumerate(movies):
        movie_id = movie["id"]
        title = movie["title"]
        year = movie.get("year")

        print(
            f"🔍 [{movie_id}] '{title}' ({year}) — consultando OMDB...",
            end=" ",
            flush=True,
        )

        try:
            omdb_data = await omdb_repo.get_by_title_and_year(title, year)

            if omdb_data.get("Response") == "False":
                print(
                    f"❌ No encontrada en OMDB: {omdb_data.get('Error', 'Unknown error')}"
                )
                results["errors"] += 1
                failed_ids.append(movie_id)
                continue

            new_fields = extract_omdb_fields(omdb_data)
            payload = {k: v for k, v in new_fields.items() if v is not None}

            if not payload:
                print("⚠️  OMDB no devolvió ratings con valor.")
                results["skipped"] += 1
                continue

            async with httpx.AsyncClient(timeout=TIMEOUT) as client:
                await patch_movie(client, movie_id, payload, headers)

            print(f"✅ Actualizada — {list(payload.keys())}")
            results["updated"] += 1

        except MovieNotFoundError:
            print("❌ No encontrada en OMDB.")
            results["errors"] += 1
            failed_ids.append(movie_id)
        except httpx.HTTPStatusError as e:
            if e.response.status_code == 401:
                print(
                    "❌ No autorizado (401). El ACCESS_TOKEN es inválido o expiró. "
                    "Deteniendo el proceso; los IDs pendientes se guardan para reintentar."
                )
                results["errors"] += 1
                failed_ids.extend(pending["id"] for pending in movies[index:])
                break
            if e.response.status_code == 429:
                print(
                    "❌ Cuota de Google Sheets agotada (429). "
                    "Deteniendo el proceso; los IDs pendientes se guardan para reintentar."
                )
                results["errors"] += 1
                failed_ids.extend(pending["id"] for pending in movies[index:])
                break
            print(f"❌ Error HTTP {e.response.status_code}: {e.response.text}")
            results["errors"] += 1
            failed_ids.append(movie_id)
        except Exception as e:
            print(f"❌ Error inesperado: {e}")
            results["errors"] += 1
            failed_ids.append(movie_id)

        await asyncio.sleep(SLEEP)

    if failed_ids:
        with open(FAILED_IDS_FILE, "w", encoding="utf-8") as file:
            file.write("\n".join(str(movie_id) for movie_id in failed_ids))

    print("\n── Resumen ─────────────────────────")
    print(f"  ✅ Actualizadas        : {results['updated']}")
    print(f"  ⏭️  Omitidas            : {results['skipped']}")
    print(f"  ❌ Errores             : {results['errors']}")
    if failed_ids:
        print(f"  📄 Ids fallidos en     : {FAILED_IDS_FILE}")
    print("────────────────────────────────────")


if __name__ == "__main__":
    asyncio.run(populate_movies())
