import argparse
import importlib.util
import math
import os
import re
from pathlib import Path

import numpy as np
import requests
from dotenv import load_dotenv
from supabase import create_client

ROOT_DIR = Path(__file__).resolve().parent.parent
load_dotenv(ROOT_DIR / ".env")

_SUPABASE_URL = os.environ.get("SUPABASE_URL")
_SUPABASE_KEY = os.environ.get("SUPABASE_SERVICE_KEY")
if not _SUPABASE_URL or not _SUPABASE_KEY:
    raise RuntimeError("Missing SUPABASE_URL or SUPABASE_SERVICE_KEY environment variables.")

supabase = create_client(_SUPABASE_URL, _SUPABASE_KEY)

_model = None
_HF_API_DISABLED = False
EMBEDDING_BACKEND = os.environ.get("EMBEDDING_BACKEND", "local").strip().lower()
HF_API_TOKEN = os.environ.get("HF_API_TOKEN") or os.environ.get("HF_TOKEN") or ""
HF_INFERENCE_URL = "https://router.huggingface.co/hf-inference/models/BAAI/bge-m3/pipeline/feature-extraction"


def get_embedding_backend() -> str:
    if EMBEDDING_BACKEND == "lightweight":
        return "lightweight"
    if EMBEDDING_BACKEND == "hf_api" and HF_API_TOKEN and not _HF_API_DISABLED:
        return "hf_api"
    if EMBEDDING_BACKEND == "auto" and HF_API_TOKEN and not _HF_API_DISABLED:
        return "hf_api"
    if importlib.util.find_spec("sentence_transformers") is None:
        return "lightweight"
    return "local"


def get_model():
    global _model
    if _model is None:
        from sentence_transformers import SentenceTransformer
        try:
            # Prefer local cache to skip multiple Hugging Face Hub HTTP HEAD requests on cold start
            _model = SentenceTransformer("BAAI/bge-m3", local_files_only=True)
        except Exception:
            _model = SentenceTransformer("BAAI/bge-m3")
    return _model


def _encode_via_hf_api(text: str) -> list[float]:
    resp = requests.post(
        HF_INFERENCE_URL,
        headers={"Authorization": f"Bearer {HF_API_TOKEN}"},
        json={"inputs": text, "options": {"wait_for_model": True}},
        timeout=8,
    )
    resp.raise_for_status()
    data = resp.json()
    vec = np.array(data[0] if isinstance(data, list) and data and isinstance(data[0], list) else data, dtype=np.float32)
    norm = float(np.linalg.norm(vec))
    if norm > 0:
        vec = vec / norm
    return vec.tolist()


def encode_query(text: str) -> list[float]:
    global _HF_API_DISABLED
    if get_embedding_backend() == "hf_api":
        try:
            return _encode_via_hf_api(text)
        except Exception as e:
            if EMBEDDING_BACKEND == "hf_api":
                raise RuntimeError(f"Hugging Face Inference API embedding failed: {e}")
            # Disable failing remote endpoint for remainder of process lifecycle in auto mode
            _HF_API_DISABLED = True
    vec = get_model().encode([text], normalize_embeddings=True, show_progress_bar=False)[0]
    return vec.tolist()


# ── Language Detection ───────────────────────────────────────────────────────
# BUG FIX #1: `import re`, LANGUAGE_PATTERNS, and detect_languages_from_prompt
# were originally placed AFTER the `if __name__ == "__main__"` guard (lines
# 182-226 in the original file).  While Python still executes module-level
# code after that guard, it means:
#   • `recommend_from_prompt` (which uses detect_languages_from_prompt) could
#     not be defined before them — contributing directly to Bug #2 below.
#   • `import re` was missing from the top-level imports entirely.
# Fix: moved everything to the correct top-level scope, before all functions.

# Ordered multi-word phrases, industry names, regional cues, and ISO codes
LANGUAGE_PATTERNS: list[tuple[re.Pattern, list[str]]] = [
    # Indian Cinema & Regional Industries
    (re.compile(r"\b(malayalam|mollywood|kerala|mallu)\b|മലയാളം", re.I), ["ml"]),
    (re.compile(r"\b(tamil|kollywood|chennai)\b|தமிழ்", re.I), ["ta"]),
    (re.compile(r"\b(telugu|tollywood|hyderabad)\b|తెలుగు", re.I), ["te"]),
    (re.compile(r"\b(hindi|bollywood)\b|हिंदी|हिन्दी", re.I), ["hi"]),
    (re.compile(r"\b(kannada|sandalwood|bengaluru|bangalore)\b|ಕನ್ನಡ", re.I), ["kn"]),
    (re.compile(r"\b(marathi)\b|मराठी", re.I), ["mr"]),
    (re.compile(r"\b(bengali|tollygunge|kolkata)\b|বাংলা", re.I), ["bn"]),
    (re.compile(r"\b(punjabi|pollywood)\b|ਪੰਜਾਬੀ", re.I), ["pa"]),
    (re.compile(r"\b(gujarati|dhollywood)\b|ગુજરાતી", re.I), ["gu"]),
    (re.compile(r"\b(odia|oriya|ollywood)\b", re.I), ["or"]),
    (re.compile(r"\b(assamese|jollywood)\b", re.I), ["as"]),
    (re.compile(r"\b(south\s*indian)\b", re.I), ["ml", "ta", "te", "kn"]),
    (re.compile(r"\b(indian|desi)\b", re.I), ["hi", "ml", "ta", "te", "kn", "mr", "bn", "pa"]),
    # Global Languages & Industries
    (re.compile(r"\b(english|hollywood|american|british)\b", re.I), ["en"]),
    (re.compile(r"\b(korean|k-?drama|k-?movie|hallyu|seoul)\b|한국어", re.I), ["ko"]),
    (re.compile(r"\b(japanese|anime|j-?movie|tokyo)\b|日本語", re.I), ["ja"]),
    (re.compile(r"\b(mandarin|chinese|sinophone|taiwanese)\b|中文", re.I), ["zh"]),
    (re.compile(r"\b(cantonese|hong\s*kong|hk\s*cinema)\b", re.I), ["cn"]),
    (re.compile(r"\b(french|france)\b", re.I), ["fr"]),
    (re.compile(r"\b(spanish|latin\s*american|mexican|argentine)\b", re.I), ["es"]),
    (re.compile(r"\b(german|austrian)\b", re.I), ["de"]),
    (re.compile(r"\b(italian|italy)\b", re.I), ["it"]),
    (re.compile(r"\b(portuguese|brazilian|brazil)\b", re.I), ["pt"]),
    (re.compile(r"\b(arabic|egyptian|middle\s*eastern)\b", re.I), ["ar"]),
    (re.compile(r"\b(persian|iranian|iran)\b", re.I), ["fa"]),
    (re.compile(r"\b(turkish|turkey)\b", re.I), ["tr"]),
    (re.compile(r"\b(nordic|scandinavian|swedish|norwegian|danish)\b", re.I), ["sv", "no", "da"]),
]


def detect_languages_from_prompt(prompt: str) -> list[str] | None:
    """Classify target ISO 639-1 language codes from explicit language, industry, or regional cues."""
    detected: list[str] = []
    for pattern, codes in LANGUAGE_PATTERNS:
        if pattern.search(prompt):
            for code in codes:
                if code not in detected:
                    detected.append(code)
    return detected or None


# ── Core Retrieval & Reranking ───────────────────────────────────────────────

def retrieve_candidates(
    query_embedding: list[float],
    top_k: int = 30,
    languages: list[str] | None = None,
) -> list[dict]:
    """Stage 1: Dense cosine similarity retrieval via pgvector RPC."""
    resp = supabase.rpc(
        "match_movies",
        {
            "query_embedding": query_embedding,
            "match_count": top_k,
            "min_similarity": 0.0,
            "filter_languages": languages,
        },
    ).execute()
    return resp.data or []


def rerank_candidates(
    candidates: list[dict],
    preferred_languages: list[str] | None = None,
    limit: int = 10,
) -> list[dict]:
    """Stage 2: Blend semantic similarity with quality/popularity signals and language preference."""
    preferred_set = {lang.lower() for lang in (preferred_languages or [])}
    scored = []

    for item in candidates:
        sim = float(item.get("similarity") or 0.0)
        vote = float(item.get("vote_average") or 0.0) / 10.0  # normalize 0..1
        pop = math.log1p(max(float(item.get("popularity") or 0.0), 0.0)) / 10.0
        pop = min(pop, 1.0)

        lang_bonus = (
            0.05
            if (preferred_set and (item.get("original_language") or "").lower() in preferred_set)
            else 0.0
        )

        # Weighted score: semantic match leads, boosted by ratings, popularity, and preferred language
        final_score = (0.72 * sim) + (0.18 * vote) + (0.10 * pop) + lang_bonus
        enriched = dict(item)
        enriched["score"] = round(final_score, 4)
        scored.append(enriched)

    scored.sort(key=lambda x: x["score"], reverse=True)
    return scored[:limit]


# ── High-level Recommend Functions ──────────────────────────────────────────

# BUG FIX #2: `recommend_from_prompt` was completely missing from this module.
# It was imported by api/main.py (`from ml.recommender import recommend_from_prompt`)
# and called by the `/recommend/prompt` POST endpoint, but was never defined —
# causing an ImportError on API startup, making ALL prompt-based and language-
# filtered recommendations fail (CineBuddy chat, home search, all genre/language
# rows).
_LIGHTWEIGHT_GENRE_CUES: list[tuple[re.Pattern, list[str]]] = [
    (re.compile(r"\b(anime|manga|shonen|ghibli)\b", re.I), ["Anime", "Animation"]),
    (re.compile(r"\b(k-?drama|korean drama|korean series)\b", re.I), ["K-Drama"]),
    (re.compile(r"\b(tv series|web series|series|tv show|shows|binge)\b", re.I), ["TV Series"]),
    (re.compile(r"\b(feel-?good|comfort|heartwarming|uplifting|relax|reflective)\b", re.I), ["Comedy", "Family", "Drama", "Romance"]),
    (re.compile(r"\b(thriller|suspense|gripping|tension|dark)\b", re.I), ["Thriller", "Crime", "Mystery"]),
    (re.compile(r"\b(crime|detective|investigation|murder|police|gritty)\b", re.I), ["Crime", "Mystery", "Thriller"]),
    (re.compile(r"\b(mind-?bending|twist|puzzle|psychological)\b", re.I), ["Mystery", "Thriller", "Science Fiction", "Sci-Fi & Fantasy"]),
    (re.compile(r"\b(action|adventure|octane|exciting)\b", re.I), ["Action", "Adventure", "Action & Adventure"]),
    (re.compile(r"\b(comedy|funny|hilarious|laugh|witty)\b", re.I), ["Comedy"]),
    (re.compile(r"\b(romance|romantic|love|date)\b", re.I), ["Romance", "Drama"]),
    (re.compile(r"\b(horror|scary|chilling|ghost|terrifying)\b", re.I), ["Horror", "Thriller"]),
    (re.compile(r"\b(sci-?fi|space|future|science fiction|fantasy)\b", re.I), ["Science Fiction", "Sci-Fi & Fantasy", "Fantasy"]),
]

_STOPWORDS = {
    "the", "and", "for", "with", "that", "this", "from", "best", "top", "good",
    "great", "movie", "movies", "film", "films", "cinema", "show", "shows", "series",
    "recommend", "suggest", "watch", "want", "feel", "like", "watching", "alone",
    "acclaimed", "masterclass", "most", "some", "about", "what", "which", "please",
    "give", "another", "more", "version", "matching", "similar", "plot", "story",
}


def _lightweight_prompt_candidates(
    prompt: str,
    languages: list[str] | None = None,
    limit: int = 10,
) -> list[dict]:
    """Zero-ML lightweight retrieval mode for 512 MB free-tier hosts (no PyTorch RAM needed)."""
    target_genres: list[str] = []
    for pat, genres in _LIGHTWEIGHT_GENRE_CUES:
        if pat.search(prompt):
            for g in genres:
                if g not in target_genres:
                    target_genres.append(g)

    is_anime = bool(re.search(r"\b(anime|manga|shonen|ghibli)\b", prompt, re.I))
    is_kdrama = bool(re.search(r"\b(k-?drama|korean drama|korean series)\b", prompt, re.I))
    is_series = bool(re.search(r"\b(tv series|web series|series|tv show|tv shows|shows|season|episodes|binge)\b", prompt, re.I))
    is_movie = bool(re.search(r"\b(movie|movies|film|films|cinema)\b", prompt, re.I))
    wants_upcoming = bool(re.search(r"\b(upcoming|unreleased|coming soon|future|next year|2027|2028)\b", prompt, re.I))
    wants_light = bool(re.search(r"\b(feel-?good|comedy|funny|hilarious|laugh|comfort|heartwarming|family)\b", prompt, re.I))
    wants_dark = bool(re.search(r"\b(horror|crime|murder|scary|dark|psychological)\b", prompt, re.I))

    keywords = [
        w for w in re.findall(r"[a-zA-Z0-9]+", prompt.lower())
        if len(w) >= 3 and w not in _STOPWORDS
    ]

    q = (
        supabase.table("movies")
        .select("tmdb_id, title, original_language, release_date, vote_average, popularity, genres, poster_path, metadata_soup")
        .not_.is_("poster_path", "null")
    )
    if languages:
        q = q.in_("original_language", languages)

    # Apply strict format constraints so "funny movie" returns films, not TV sitcoms
    if is_anime:
        q = q.overlaps("genres", ["Anime"])
    elif is_kdrama:
        q = q.overlaps("genres", ["K-Drama"])
    elif is_series and not is_movie:
        q = q.gte("tmdb_id", 100_000_000)
    elif is_movie and not is_series:
        q = q.lt("tmdb_id", 100_000_000)

    if target_genres:
        q = q.overlaps("genres", target_genres)

    # Fetch both popular current hits AND established top-rated classics (popularity >= 8.0 filters out 1-vote stubs)
    fetch_cap = max(limit * 4, 45)
    rows = q.order("popularity", desc=True).limit(fetch_cap).execute().data or []

    q_top = (
        supabase.table("movies")
        .select("tmdb_id, title, original_language, release_date, vote_average, popularity, genres, poster_path, metadata_soup")
        .not_.is_("poster_path", "null")
        .gte("popularity", 8.0)
        .lt("vote_average", 9.3)
    )
    if languages:
        q_top = q_top.in_("original_language", languages)
    if is_anime:
        q_top = q_top.overlaps("genres", ["Anime"])
    elif is_kdrama:
        q_top = q_top.overlaps("genres", ["K-Drama"])
    elif is_series and not is_movie:
        q_top = q_top.gte("tmdb_id", 100_000_000)
    elif is_movie and not is_series:
        q_top = q_top.lt("tmdb_id", 100_000_000)
    if target_genres:
        q_top = q_top.overlaps("genres", target_genres)

    top_rated_rows = q_top.order("vote_average", desc=True).limit(fetch_cap).execute().data or []
    seen_fetch = {int(r["tmdb_id"]) for r in rows}
    for tr in top_rated_rows:
        if int(tr["tmdb_id"]) not in seen_fetch:
            rows.append(tr)
            seen_fetch.add(int(tr["tmdb_id"]))

    # Broaden only if strict constraints returned fewer than requested
    if len(rows) < limit:
        q2 = (
            supabase.table("movies")
            .select("tmdb_id, title, original_language, release_date, vote_average, popularity, genres, poster_path, metadata_soup")
            .not_.is_("poster_path", "null")
        )
        if languages:
            q2 = q2.in_("original_language", languages)
        if is_movie and not is_series and not is_anime and not is_kdrama:
            q2 = q2.lt("tmdb_id", 100_000_000)
        elif (is_series or is_kdrama) and not is_movie:
            q2 = q2.gte("tmdb_id", 100_000_000)
        extra = q2.order("popularity", desc=True).limit(max(limit * 3, 40)).execute().data or []
        for r in extra:
            if int(r["tmdb_id"]) not in seen_fetch:
                rows.append(r)
                seen_fetch.add(int(r["tmdb_id"]))

    target_set = set(target_genres)
    scored_candidates: list[dict] = []
    today_iso = re.sub(r"[^0-9-]", "", os.environ.get("TODAY_OVERRIDE", "")) or None
    if not today_iso:
        from datetime import date
        today_iso = date.today().isoformat()

    for r in rows:
        item = dict(r)
        item_genres = set(item.get("genres") or [])
        if is_kdrama and (item_genres & {"Reality", "Talk", "News"}):
            continue

        pop_val = float(item.get("popularity") or 0.0)
        vote_val = float(item.get("vote_average") or 0.0)
        rel_str = (item.get("release_date") or "").strip()

        # Skip obscure zero-vote/low-confidence 10.0 stubs unless keyword explicitly matches title
        title_lower = (item.get("title") or "").lower()
        kw_title_hit = any(kw in title_lower for kw in keywords)
        if (pop_val < 5.0 or vote_val >= 9.4) and not kw_title_hit:
            if vote_val >= 9.4:
                continue

        text_blob = f"{title_lower} {(item.get('metadata_soup') or '').lower()}"
        genre_hits = len(item_genres & target_set)
        kw_hits = sum(1 for kw in keywords if kw in text_blob)

        sim = 0.60 + min(0.24, genre_hits * 0.08) + min(0.14, kw_hits * 0.04)
        if wants_light and not wants_dark and (item_genres & {"Horror", "Crime"}):
            sim -= 0.14
        if not wants_upcoming and rel_str and rel_str[:10] > today_iso:
            # Prefer actually released watchable titles unless user asks for upcoming
            sim -= 0.18
        if pop_val < 4.0:
            sim -= 0.12

        item["similarity"] = round(max(0.10, min(0.98, sim)), 4)
        scored_candidates.append(item)

    return rerank_candidates(scored_candidates, preferred_languages=languages, limit=limit)


def recommend_from_prompt(
    prompt: str,
    languages: list[str] | None = None,
    limit: int = 10,
) -> list[dict]:
    """Encode a natural-language prompt and retrieve + rerank matching movies.

    Language resolution priority:
      1. Explicit `languages` list passed by the caller (e.g. ["ml"] for a
         Malayalam Cinema row) — used as a hard vector-search filter.
      2. Auto-detected codes from the prompt text itself when no explicit list
         is supplied (e.g. "best korean thriller" -> ["ko"]).
      3. No filter — search the full catalogue when neither source yields codes.
    """
    effective_langs = languages if languages else detect_languages_from_prompt(prompt)

    if get_embedding_backend() == "lightweight":
        return _lightweight_prompt_candidates(prompt, languages=effective_langs, limit=limit)

    query_vec = encode_query(prompt)
    candidates = retrieve_candidates(
        query_vec,
        top_k=max(limit * 4, 40),
        languages=effective_langs,
    )
    return rerank_candidates(candidates, preferred_languages=effective_langs, limit=limit)


def recommend_similar_to_movie(
    tmdb_id: int,
    languages: list[str] | None = None,
    limit: int = 10,
) -> list[dict]:
    row = (
        supabase.table("movies")
        .select("tmdb_id, title, embedding")
        .eq("tmdb_id", tmdb_id)
        .single()
        .execute()
    ).data
    if not row or not row.get("embedding"):
        raise ValueError(f"Movie {tmdb_id} not found or missing embedding.")

    emb = row["embedding"]
    if isinstance(emb, str):
        emb = [float(x) for x in emb.strip().strip("[]").split(",") if x.strip()]

    candidates = retrieve_candidates(emb, top_k=max(limit * 3, 25), languages=languages)
    filtered = [c for c in candidates if int(c["tmdb_id"]) != tmdb_id]
    return rerank_candidates(filtered, preferred_languages=languages, limit=limit)


def recommend_for_user(
    user_id: str,
    limit: int = 10,
    exclude_interacted: bool = True,
) -> list[dict]:
    """Recommend movies using the user's `taste_embedding` and `preferred_languages`."""
    user_row = (
        supabase.table("users")
        .select("id, taste_embedding, preferred_languages")
        .eq("id", user_id)
        .single()
        .execute()
    ).data
    if not user_row:
        raise ValueError(f"User {user_id} not found.")

    raw_vec = user_row.get("taste_embedding")
    if not raw_vec:
        raise ValueError(f"User {user_id} has no taste_embedding yet. Log interactions first.")

    if isinstance(raw_vec, str):
        taste_vec = [float(x) for x in raw_vec.strip().strip("[]").split(",") if x.strip()]
    else:
        taste_vec = list(raw_vec)

    preferred_langs = user_row.get("preferred_languages") or None

    seen_ids: set[int] = set()
    if exclude_interacted:
        inter_rows = (
            supabase.table("user_interactions")
            .select("tmdb_id")
            .eq("user_id", user_id)
            .execute()
        ).data or []
        seen_ids = {int(r["tmdb_id"]) for r in inter_rows if r.get("tmdb_id") is not None}

    # BUG FIX #3: The original code passed `languages=None` to retrieve_candidates,
    # completely ignoring the user's preferred_languages during the vector search
    # stage.  Only the soft +0.05 rerank bonus was applied, so users who prefer
    # Malayalam & English could still receive a majority of unrelated-language
    # results ranked above their actual preferences.
    # Fix: pass preferred_langs as the hard language filter.  top_k is raised to
    # 50 (was 30) to keep the candidate pool large enough after filtering.
    candidates = retrieve_candidates(
        taste_vec,
        top_k=max(limit * 4, 50),
        languages=preferred_langs,
    )
    filtered = [c for c in candidates if int(c["tmdb_id"]) not in seen_ids]
    return rerank_candidates(filtered, preferred_languages=preferred_langs, limit=limit)


if __name__ == "__main__":
    # BUG FIX #4: The original __main__ block called recommend_from_prompt at
    # line 170, but that function was never defined — it would always raise a
    # NameError when running this module directly.  Now that the function exists
    # above, CLI testing works correctly.
    parser = argparse.ArgumentParser(description="Test NextMovie retrieve-and-rerank engine")
    parser.add_argument("--query", type=str, default="mind-bending sci-fi thriller with twist endings")
    parser.add_argument("--tmdb-id", type=int, default=None, help="Recommend similar to a TMDB movie ID")
    parser.add_argument("--langs", type=str, default=None, help="Comma-separated language codes, e.g. en,ml,hi")
    parser.add_argument("--limit", type=int, default=8)
    parser.add_argument("--user-id", type=str, default=None, help="Recommend using user's taste_embedding")
    args = parser.parse_args()

    lang_list = [x.strip() for x in args.langs.split(",")] if args.langs else None

    if args.user_id:
        results = recommend_for_user(args.user_id, limit=args.limit)
        header = f"Personalized recommendations for user {args.user_id}"
    elif args.tmdb_id:
        results = recommend_similar_to_movie(args.tmdb_id, languages=lang_list, limit=args.limit)
        header = f"Similar to TMDB #{args.tmdb_id}"
    else:
        results = recommend_from_prompt(args.query, languages=lang_list, limit=args.limit)
        header = f"Results for: '{args.query}'"

    print(f"\n=== {header} ===")
    for idx, m in enumerate(results, 1):
        yr = (m.get("release_date") or "????")[:4]
        print(
            f"{idx:2d}. {m['title']} ({yr}) [{m.get('original_language')}] "
            f"| score={m['score']} | sim={round(float(m.get('similarity') or 0), 4)} "
            f"| rating={m.get('vote_average')}"
        )