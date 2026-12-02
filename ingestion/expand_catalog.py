import os
import sys
import time
import requests
from pathlib import Path
from dotenv import load_dotenv
from supabase import create_client

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

load_dotenv(ROOT_DIR / ".env")

TMDB_TOKEN = os.environ["TMDB_READ_ACCESS_TOKEN"]
SUPABASE_URL = os.environ["SUPABASE_URL"]
SUPABASE_KEY = os.environ["SUPABASE_SERVICE_KEY"]

TMDB_HEADERS = {
    "Authorization": f"Bearer {TMDB_TOKEN}",
    "accept": "application/json",
}

supabase = create_client(SUPABASE_URL, SUPABASE_KEY)
TMDB_BASE = "https://api.themoviedb.org/3"

TV_GENRE_MAP = {
    10759: "Action & Adventure", 16: "Animation", 35: "Comedy", 80: "Crime",
    99: "Documentary", 18: "Drama", 10751: "Family", 10762: "Kids",
    9648: "Mystery", 10763: "News", 10764: "Reality", 10765: "Sci-Fi & Fantasy",
    10766: "Soap", 10767: "Talk", 10768: "War & Politics", 37: "Western"
}

MOVIE_GENRE_MAP = {
    28: "Action", 12: "Adventure", 16: "Animation", 35: "Comedy", 80: "Crime",
    99: "Documentary", 18: "Drama", 10751: "Family", 14: "Fantasy", 36: "History",
    27: "Horror", 10402: "Music", 9648: "Mystery", 10749: "Romance", 878: "Science Fiction",
    10770: "TV Movie", 53: "Thriller", 10752: "War", 37: "Western"
}

def expand_all_catalogs():
    print("==================================================")
    print("EXPANDING NEXTMOVIE CATALOG: MOVIES, SERIES, DRAMAS & ANIME")
    print("==================================================")

    total_upserted = 0
    seen_ids = set()

    # Preload existing IDs from DB to avoid duplicate network fetches
    print("Fetching existing IDs from Supabase...")
    start = 0
    while True:
        resp = supabase.table("movies").select("tmdb_id").range(start, start + 999).execute()
        rows = resp.data or []
        for r in rows:
            if "tmdb_id" in r:
                seen_ids.add(int(r["tmdb_id"]))
        if len(rows) < 1000:
            break
        start += 1000
    print(f"Preloaded {len(seen_ids)} existing titles in database.")

    # ─────────────────────────────────────────────────────────────
    # PART 1: TELEVISION SERIES, DRAMAS & ANIME (/discover/tv)
    # ─────────────────────────────────────────────────────────────
    tv_targets = [
        # Anime Series (Top Acclaimed & Popular)
        {
            "name": "Anime (Top Voted & Popular)",
            "params": {"with_original_language": "ja", "with_genres": "16", "vote_count.gte": 20},
            "extra_tags": ["Anime", "TV Series"],
            "pages": 12, # ~240 titles
        },
        # Korean Dramas & Asian Dramas (Scripted K-Dramas, excluding Reality/Talk/News variety)
        {
            "name": "K-Dramas (Top Voted & Popular)",
            "params": {"with_original_language": "ko", "without_genres": "10764,10767,10763", "vote_count.gte": 15},
            "extra_tags": ["K-Drama", "TV Series"],
            "pages": 12, # ~240 titles
        },
        # Indian Web Series & Shows
        {
            "name": "Indian Web Series",
            "params": {"with_origin_country": "IN", "vote_count.gte": 8},
            "extra_tags": ["Indian Series", "TV Series"],
            "pages": 8, # ~160 titles
        },
        # Global Acclaimed Series & HBO/Netflix Blockbusters
        {
            "name": "Global Acclaimed TV Shows",
            "params": {"sort_by": "vote_count.desc", "vote_count.gte": 250},
            "extra_tags": ["TV Series"],
            "pages": 12, # ~240 titles
        },
        # Trending TV Series & New Releases
        {
            "name": "Trending Binge-Worthy Series",
            "params": {"sort_by": "popularity.desc", "vote_count.gte": 50},
            "extra_tags": ["TV Series"],
            "pages": 10, # ~200 titles
        },
    ]

    for target in tv_targets:
        cat_name = target["name"]
        params = target["params"]
        extra_tags = target["extra_tags"]
        pages = target["pages"]
        cat_count = 0

        for page in range(1, pages + 1):
            query = {**params, "page": page, "include_adult": "false"}
            try:
                res = requests.get(f"{TMDB_BASE}/discover/tv", headers=TMDB_HEADERS, params=query, timeout=12)
                if res.status_code != 200:
                    break
                results = res.json().get("results", [])
                if not results:
                    break

                batch_rows = []
                for s in results:
                    raw_id = s.get("id")
                    offset_id = raw_id + 100_000_000
                    if not raw_id or offset_id in seen_ids:
                        continue
                    seen_ids.add(offset_id)

                    title = s.get("name") or s.get("original_name")
                    overview = (s.get("overview") or "").strip()
                    poster = s.get("poster_path")
                    if not title or not poster:
                        continue

                    air_date = s.get("first_air_date") or None
                    year = air_date[:4] if air_date else "????"
                    lang = s.get("original_language") or "en"

                    raw_genres = [TV_GENRE_MAP[gid] for gid in s.get("genre_ids", []) if gid in TV_GENRE_MAP]
                    genres = list(dict.fromkeys(extra_tags + raw_genres))

                    type_label = "Anime Series" if "Anime" in extra_tags else ("K-Drama" if "K-Drama" in extra_tags else "TV Series")
                    soup = f"{title} ({year}). Format: {type_label}. Language: {lang}. Genres: {', '.join(genres)}. Synopsis: {overview or 'Acclaimed television drama.'}"

                    batch_rows.append({
                        "tmdb_id": offset_id,
                        "title": title,
                        "original_language": lang,
                        "release_date": air_date,
                        "popularity": float(s.get("popularity", 0.0)),
                        "vote_average": float(s.get("vote_average", 0.0)),
                        "genres": genres,
                        "poster_path": poster,
                        "metadata_soup": soup,
                    })

                if batch_rows:
                    supabase.table("movies").upsert(batch_rows, on_conflict="tmdb_id").execute()
                    cat_count += len(batch_rows)
                    total_upserted += len(batch_rows)

                time.sleep(0.12)
            except Exception as e:
                print(f"Exception on {cat_name} page {page}: {e}")
                break

        print(f"Upserted {cat_count} new titles for {cat_name}")

    # ─────────────────────────────────────────────────────────────
    # PART 2: FILMS & ANIME MOVIES (/discover/movie)
    # ─────────────────────────────────────────────────────────────
    movie_targets = [
        # Japanese Anime Movies & Masterpieces
        {
            "name": "Anime Feature Films (Japanese)",
            "params": {"with_original_language": "ja", "with_genres": "16", "vote_count.gte": 25},
            "extra_tags": ["Anime"],
            "pages": 8, # ~160 anime films
        },
        # Malayalam Cinema (Mollywood)
        {
            "name": "Malayalam Cinema (Mollywood)",
            "params": {"with_original_language": "ml", "vote_count.gte": 5},
            "extra_tags": [],
            "pages": 10, # ~200 Malayalam films
        },
        # Tamil Cinema (Kollywood)
        {
            "name": "Tamil Cinema (Kollywood)",
            "params": {"with_original_language": "ta", "vote_count.gte": 10},
            "extra_tags": [],
            "pages": 10, # ~200 Tamil films
        },
        # Telugu Cinema (Tollywood)
        {
            "name": "Telugu Cinema (Tollywood)",
            "params": {"with_original_language": "te", "vote_count.gte": 8},
            "extra_tags": [],
            "pages": 10, # ~200 Telugu films
        },
        # Hindi Cinema (Bollywood)
        {
            "name": "Hindi Cinema (Bollywood)",
            "params": {"with_original_language": "hi", "vote_count.gte": 15},
            "extra_tags": [],
            "pages": 10, # ~200 Hindi films
        },
        # Kannada Cinema (Sandalwood)
        {
            "name": "Kannada Cinema (Sandalwood)",
            "params": {"with_original_language": "kn", "vote_count.gte": 4},
            "extra_tags": [],
            "pages": 6, # ~120 Kannada films
        },
        # Korean Cinema (Hallyu Movies)
        {
            "name": "Korean Cinema (Hallyu Movies)",
            "params": {"with_original_language": "ko", "vote_count.gte": 20},
            "extra_tags": [],
            "pages": 8, # ~160 Korean films
        },
        # Japanese Live-Action Cinema
        {
            "name": "Japanese Cinema (Live Action)",
            "params": {"with_original_language": "ja", "without_genres": "16", "vote_count.gte": 15},
            "extra_tags": [],
            "pages": 8, # ~160 Japanese films
        },
        # Spanish & Latin American Cinema
        {
            "name": "Spanish & Latin American Cinema",
            "params": {"with_original_language": "es", "vote_count.gte": 25},
            "extra_tags": [],
            "pages": 8, # ~160 Spanish films
        },
        # French Cinema
        {
            "name": "French Cinema",
            "params": {"with_original_language": "fr", "vote_count.gte": 25},
            "extra_tags": [],
            "pages": 8, # ~160 French films
        },
        # German Cinema
        {
            "name": "German Cinema",
            "params": {"with_original_language": "de", "vote_count.gte": 20},
            "extra_tags": [],
            "pages": 6, # ~120 German films
        },
        # Italian Cinema
        {
            "name": "Italian Cinema",
            "params": {"with_original_language": "it", "vote_count.gte": 20},
            "extra_tags": [],
            "pages": 6, # ~120 Italian films
        },
        # Global English Classics & Blockbusters
        {
            "name": "Global English Masterpieces",
            "params": {"with_original_language": "en", "sort_by": "vote_count.desc", "vote_count.gte": 500},
            "extra_tags": [],
            "pages": 10, # ~200 global films
        },
    ]

    for target in movie_targets:
        cat_name = target["name"]
        params = target["params"]
        extra_tags = target["extra_tags"]
        pages = target["pages"]
        cat_count = 0

        for page in range(1, pages + 1):
            query = {**params, "page": page, "include_adult": "false"}
            try:
                res = requests.get(f"{TMDB_BASE}/discover/movie", headers=TMDB_HEADERS, params=query, timeout=12)
                if res.status_code != 200:
                    break
                results = res.json().get("results", [])
                if not results:
                    break

                batch_rows = []
                for m in results:
                    raw_id = m.get("id")
                    if not raw_id or raw_id in seen_ids:
                        continue
                    seen_ids.add(raw_id)

                    title = m.get("title") or m.get("original_title")
                    overview = (m.get("overview") or "").strip()
                    poster = m.get("poster_path")
                    if not title or not poster:
                        continue

                    rel_date = m.get("release_date") or None
                    year = rel_date[:4] if rel_date else "????"
                    lang = m.get("original_language") or "en"

                    raw_genres = [MOVIE_GENRE_MAP[gid] for gid in m.get("genre_ids", []) if gid in MOVIE_GENRE_MAP]
                    genres = list(dict.fromkeys(extra_tags + raw_genres))

                    soup = f"{title} ({year}). Language: {lang}. Genres: {', '.join(genres) or 'Cinema'}. Plot: {overview or 'Acclaimed film.'}"

                    batch_rows.append({
                        "tmdb_id": raw_id,
                        "title": title,
                        "original_language": lang,
                        "release_date": rel_date,
                        "popularity": float(m.get("popularity", 0.0)),
                        "vote_average": float(m.get("vote_average", 0.0)),
                        "genres": genres,
                        "poster_path": poster,
                        "metadata_soup": soup,
                    })

                if batch_rows:
                    supabase.table("movies").upsert(batch_rows, on_conflict="tmdb_id").execute()
                    cat_count += len(batch_rows)
                    total_upserted += len(batch_rows)

                time.sleep(0.12)
            except Exception as e:
                print(f"Exception on {cat_name} page {page}: {e}")
                break

        print(f"Upserted {cat_count} new films for {cat_name}")

    print(f"\n==================================================")
    print(f"CATALOG EXPANSION COMPLETE!")
    print(f"Total new titles ingested into Supabase: {total_upserted}")
    print(f"Total catalog size is now: {len(seen_ids)}")
    print(f"==================================================")

    # Automatically compute BAAI/bge-m3 embeddings for all newly ingested titles
    if total_upserted > 0:
        print("\nStarting BAAI/bge-m3 embedding pass for all newly ingested titles...")
        from ml.encoder import run_encoder
        run_encoder(batch_size=48)

if __name__ == "__main__":
    expand_all_catalogs()
