import argparse
import os
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

import requests
from dotenv import load_dotenv
from supabase import create_client

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

load_dotenv(ROOT_DIR / ".env")

TMDB_TOKEN = os.environ.get("TMDB_READ_ACCESS_TOKEN", "")
SUPABASE_URL = os.environ.get("SUPABASE_URL", "")
SUPABASE_KEY = os.environ.get("SUPABASE_SERVICE_KEY", "")

if not TMDB_TOKEN or not SUPABASE_URL or not SUPABASE_KEY:
    raise RuntimeError(
        "Missing required environment variables: TMDB_READ_ACCESS_TOKEN, SUPABASE_URL, SUPABASE_SERVICE_KEY."
    )

TMDB_HEADERS = {
    "Authorization": f"Bearer {TMDB_TOKEN}",
    "accept": "application/json",
}
TMDB_BASE = "https://api.themoviedb.org/3"
RENDER_DOCS_URL = "https://nextmovie-hznw.onrender.com/docs"

supabase = create_client(SUPABASE_URL, SUPABASE_KEY)

DEFAULT_MOVIE_GENRE_MAP = {
    28: "Action",
    12: "Adventure",
    16: "Animation",
    35: "Comedy",
    80: "Crime",
    99: "Documentary",
    18: "Drama",
    10751: "Family",
    14: "Fantasy",
    36: "History",
    27: "Horror",
    10402: "Music",
    9648: "Mystery",
    10749: "Romance",
    878: "Science Fiction",
    10770: "TV Movie",
    53: "Thriller",
    10752: "War",
    37: "Western",
}


def fetch_movie_genre_map() -> dict[int, str]:
    """Fetch official TMDB movie genre mapping with static fallback."""
    try:
        resp = requests.get(f"{TMDB_BASE}/genre/movie/list", headers=TMDB_HEADERS, timeout=10)
        if resp.status_code == 200:
            genres = resp.json().get("genres", [])
            mapping = {int(g["id"]): g["name"] for g in genres if g.get("id") and g.get("name")}
            if mapping:
                return mapping
    except Exception as e:
        print(f"Genre list fallback note: {e}")
    return dict(DEFAULT_MOVIE_GENRE_MAP)


def tmdb_get(endpoint: str, params: dict | None = None) -> dict:
    """Perform a TMDB GET request with basic rate-limit retry handling."""
    url = f"{TMDB_BASE}{endpoint}"
    for attempt in range(3):
        try:
            resp = requests.get(url, headers=TMDB_HEADERS, params=params or {}, timeout=15)
            if resp.status_code == 200:
                return resp.json()
            if resp.status_code == 429:
                time.sleep(1.5 * (attempt + 1))
                continue
            print(f"TMDB warning ({endpoint}): HTTP {resp.status_code}")
            return {}
        except requests.RequestException as e:
            print(f"TMDB request warning ({endpoint}): {e}")
            time.sleep(1.0)
    return {}


def build_movie_row(raw: dict, genre_map: dict[int, str]) -> dict | None:
    """Map TMDB movie JSON to exact existing Supabase `movies` table columns."""
    tmdb_id = raw.get("id")
    title = (raw.get("title") or raw.get("original_title") or "").strip()
    if not tmdb_id or not title or raw.get("adult") or raw.get("video"):
        return None

    raw_date = (raw.get("release_date") or "").strip()
    release_date = raw_date if len(raw_date) >= 4 else None
    year = release_date[:4] if release_date else "Unknown"
    orig_lang = (raw.get("original_language") or "en").strip()
    overview = (raw.get("overview") or "").strip()

    genres = [genre_map[gid] for gid in (raw.get("genre_ids") or []) if gid in genre_map]
    if not genres:
        genres = ["Cinema"]

    # Match ml/encoder.py & ingestion/daily_sync.py metadata_soup structure cleanly
    metadata_soup = (
        f"{title} ({year}). Language: {orig_lang}. "
        f"Genres: {', '.join(genres)}. "
        f"Plot: {overview or 'Acclaimed cinema release.'}"
    )

    return {
        "tmdb_id": int(tmdb_id),
        "title": title,
        "original_language": orig_lang,
        "release_date": release_date,
        "popularity": float(raw.get("popularity") or 0.0),
        "vote_average": float(raw.get("vote_average") or 0.0),
        "genres": genres,
        "poster_path": raw.get("poster_path") or None,
        "metadata_soup": metadata_soup,
    }


def collect_tmdb_movies(days_back: int, pages: int, genre_map: dict[int, str]) -> list[dict]:
    """Fetch newly released, upcoming, trending, and now-playing movies from TMDB."""
    now_utc = datetime.now(timezone.utc).date()
    start_date = (now_utc - timedelta(days=days_back)).isoformat()
    today_str = now_utc.isoformat()
    future_str = (now_utc + timedelta(days=180)).isoformat()

    sources: list[tuple[str, str, dict]] = [
        ("Trending Weekly", "/trending/movie/week", {}),
        ("Trending Daily", "/trending/movie/day", {}),
        ("Now Playing", "/movie/now_playing", {}),
        ("Upcoming", "/movie/upcoming", {}),
        (
            f"Newly Released (last {days_back}d)",
            "/discover/movie",
            {
                "primary_release_date.gte": start_date,
                "primary_release_date.lte": today_str,
                "sort_by": "popularity.desc",
                "include_adult": "false",
                "include_video": "false",
            },
        ),
        (
            "Upcoming Discover (next 180d)",
            "/discover/movie",
            {
                "primary_release_date.gte": today_str,
                "primary_release_date.lte": future_str,
                "sort_by": "popularity.desc",
                "include_adult": "false",
                "include_video": "false",
            },
        ),
    ]

    by_id: dict[int, dict] = {}
    for label, endpoint, extra_params in sources:
        source_count = 0
        for page in range(1, pages + 1):
            data = tmdb_get(endpoint, {**extra_params, "page": page})
            results = data.get("results") or []
            if not results:
                break
            for raw in results:
                row = build_movie_row(raw, genre_map)
                if row and row["tmdb_id"] not in by_id:
                    by_id[row["tmdb_id"]] = row
                    source_count += 1
            time.sleep(0.1)
        print(f"Fetched {source_count} unique candidate(s) from {label}")

    return list(by_id.values())


def upsert_movies(rows: list[dict], batch_size: int = 50) -> int:
    """Upsert fetched movie rows into Supabase `movies` using existing schema columns."""
    if not rows:
        print("No movie rows to upsert.")
        return 0

    upserted = 0
    for i in range(0, len(rows), batch_size):
        batch = rows[i : i + batch_size]
        supabase.table("movies").upsert(batch, on_conflict="tmdb_id").execute()
        upserted += len(batch)
    print(f"Upserted {upserted} movies into Supabase.")
    return upserted


def load_bge_model():
    """Load BAAI/bge-m3 model (matching ml/encoder.py)."""
    from sentence_transformers import SentenceTransformer

    print("Loading BAAI/bge-m3 model...")
    try:
        return SentenceTransformer("BAAI/bge-m3", local_files_only=True)
    except Exception:
        return SentenceTransformer("BAAI/bge-m3")


def embed_null_movies(max_embed: int | None = None, batch_size: int = 32) -> int:
    """Query Supabase for rows where `embedding` is NULL and compute normalized BAAI/bge-m3 vectors."""
    if max_embed is not None and max_embed <= 0:
        print("Skipping embedding step (--max-embed <= 0).")
        return 0

    query = (
        supabase.table("movies")
        .select("tmdb_id, metadata_soup")
        .is_("embedding", "null")
        .not_.is_("metadata_soup", "null")
        .order("popularity", desc=True)
    )
    if max_embed is not None:
        query = query.limit(max_embed)
    else:
        query = query.limit(1000)

    movies = query.execute().data or []
    movies = [m for m in movies if (m.get("metadata_soup") or "").strip()]

    if not movies:
        print("All eligible movies already have embeddings!")
        return 0

    model = load_bge_model()
    print(f"Generating BAAI/bge-m3 embeddings for {len(movies)} movies in batches of {batch_size}...")
    updated = 0

    for i in range(0, len(movies), batch_size):
        batch = movies[i : i + batch_size]
        texts = [m["metadata_soup"] for m in batch]
        vectors = model.encode(texts, normalize_embeddings=True, show_progress_bar=False).tolist()

        for movie, vector in zip(batch, vectors):
            supabase.table("movies").update({"embedding": vector}).eq(
                "tmdb_id", movie["tmdb_id"]
            ).execute()
            updated += 1

        print(f"Embedded {updated}/{len(movies)} movies...")

    print(f"Done! Total movies embedded: {updated}")
    return updated


def notify_render(skip_ping: bool) -> None:
    """Trigger optional Render deploy hook or warm-ping the live Render service."""
    if skip_ping:
        print("Skipping Render notification (--skip-render-ping).")
        return

    hook_url = os.environ.get("RENDER_DEPLOY_HOOK_URL", "").strip()
    if hook_url:
        try:
            resp = requests.post(hook_url, timeout=15)
            print(f"Triggered RENDER_DEPLOY_HOOK_URL -> HTTP {resp.status_code}")
        except Exception as e:
            print(f"Render deploy hook warning: {e}")

    try:
        resp = requests.get(RENDER_DOCS_URL, timeout=45)
        print(f"Pinged {RENDER_DOCS_URL} -> HTTP {resp.status_code}")
    except Exception as e:
        print(f"Render warm-ping warning: {e}")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Automated TMDB catalog and BAAI/bge-m3 embedding sync for NextMovie")
    parser.add_argument("--days-back", type=int, default=14, help="Lookback window in days for newly released movies")
    parser.add_argument("--pages", type=int, default=2, help="Number of TMDB pages to fetch per feed")
    parser.add_argument(
        "--max-embed",
        type=int,
        default=None,
        help="Maximum NULL-embedding rows to encode per run (default: up to 1000)",
    )
    parser.add_argument("--skip-render-ping", action="store_true", help="Skip calling Render deploy hook / docs ping")
    return parser.parse_args()


def main():
    args = parse_args()
    print("=== NextMovie Automated Catalog & Embedding Sync ===")
    print(f"Config: days_back={args.days_back}, pages={args.pages}, max_embed={args.max_embed}, skip_render_ping={args.skip_render_ping}")

    genre_map = fetch_movie_genre_map()
    rows = collect_tmdb_movies(days_back=args.days_back, pages=args.pages, genre_map=genre_map)
    upsert_movies(rows)
    embed_null_movies(max_embed=args.max_embed, batch_size=32)
    notify_render(skip_ping=args.skip_render_ping)
    print("=== Auto Sync Complete ===")


if __name__ == "__main__":
    main()
