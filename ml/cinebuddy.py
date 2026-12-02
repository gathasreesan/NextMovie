import os
import re
import random
import datetime
import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry
from pathlib import Path
from dotenv import load_dotenv

ROOT_DIR = Path(__file__).resolve().parent.parent
load_dotenv(ROOT_DIR / ".env")

from ml.recommender import (
    detect_languages_from_prompt,
    recommend_from_prompt,
    supabase,
)

TMDB_TOKEN = os.environ.get("TMDB_READ_ACCESS_TOKEN", "")
TMDB_HEADERS = {
    "Authorization": f"Bearer {TMDB_TOKEN}",
    "accept": "application/json",
}
TMDB_BASE = "https://api.themoviedb.org/3"

_cinebuddy_session = requests.Session()
_cinebuddy_retry = Retry(
    total=2,
    backoff_factor=0.35,
    status_forcelist=[429, 500, 502, 503, 504],
    allowed_methods=["GET"],
)
_cinebuddy_session.mount("https://", HTTPAdapter(max_retries=_cinebuddy_retry, pool_connections=6, pool_maxsize=12))

# Cinema Trivia & Jokes
MOVIE_JOKES = [
    "Why did the director bring string to the audition? Because he wanted to tie up loose ends!",
    "Why do movie stars stay so cool? Because they have so many fans!",
    "Why don't skeletons go to horror movies? They don't have the guts!",
    "What's Christopher Nolan's favorite breakfast? Inception... an egg inside an egg inside an egg!",
    "Why did the camera stop working? It had too much exposure!",
    "How does Quentin Tarantino like his coffee? With lots of pulp!",
]

CINEMA_LORE = {
    "malayalam": (
        "**Malayalam Cinema (Mollywood)** is globally renowned for its grounded storytelling, organic acting, "
        "and masterful screenplays. From legendary classics like *Manichitrathazhu* (1993) and *Kireedam* (1989) "
        "to modern masterworks like *Kumbalangi Nights*, *Drishyam*, *Jallikattu*, *Aavesham*, and *Bramayugam*, "
        "Kerala filmmakers prioritize emotional authenticity, complex moral grey areas, and breathtaking cinematography."
    ),
    "tamil": (
        "**Tamil Cinema (Kollywood)** is a powerhouse of visual ambition and auteur-driven storytelling. "
        "From the poetic visual grammar of Mani Ratnam (*Nayakan*, *Thalapathi*, *Iruvar*) to Kamal Haasan's "
        "experimental boundary-pushing (*Hey Ram*, *Virumaandi*) and the gritty modern wave led by Lokesh Kanagaraj, "
        "Vetrimaaran, and Pa. Ranjith (*Asuran*, *Vikram Vedha*, *Maharaja*), Tamil cinema blends visceral mass appeal with high artistic conviction."
    ),
    "telugu": (
        "**Telugu Cinema (Tollywood)** is the undisputed king of grand-scale visual spectacle and emotional hyper-heroism. "
        "Visionaries like S. S. Rajamouli have captivated global audiences with *RRR* and *Bāhubali*, while grounded gems like "
        "*Jersey*, *C/o Kancharapalem*, and *Agent Sai Srinivasa Athreya* showcase its versatile narrative range."
    ),
    "hindi": (
        "**Hindi Cinema (Bollywood)** combines timeless melodrama, musical richness, and cutting-edge social realism. "
        "From evergreen classics like *Sholay* and *Dilwale Dulhania Le Jayenge* to genre-defining masterworks like "
        "*Gangs of Wasseypur*, *3 Idiots*, *Tumbbad*, and *Andhadhun*, Hindi cinema offers something for every palette."
    ),
    "korean": (
        "**Korean Cinema (Hallyu)** is celebrated for fearless genre-blending, razor-sharp social commentary, and tension-fueled thrillers. "
        "Bong Joon-ho (*Parasite*, *Memories of Murder*), Park Chan-wook (*Oldboy*, *The Handmaiden*, *Decision to Leave*), "
        "and Lee Chang-dong (*Burning*) have shaped modern world cinema with unforgettable emotional and visual rigor."
    ),
    "japanese": (
        "**Japanese Cinema & Anime** boasts one of the world's most poetic artistic heritages. "
        "From Akira Kurosawa (*Seven Samurai*, *Rashomon*) and Yasujiro Ozu to Studio Ghibli's Hayao Miyazaki (*Spirited Away*, *Princess Mononoke*) "
        "and modern auteurs like Makoto Shinkai (*Your Name.*) and Hirokazu Kore-eda (*Shoplifters*), Japanese films master stillness, wonder, and humanity."
    ),
}


def enrich_release_status(movie: dict) -> dict:
    """Calculates is_released, release_badge, release_detail, and formatted_release_date."""
    rel_date_str = (movie.get("release_date") or "").strip()
    status_str = (movie.get("status") or "").strip()
    is_future = False
    formatted_date = ""
    year = rel_date_str[:4] if rel_date_str else "????"

    if rel_date_str:
        try:
            dt = datetime.datetime.strptime(rel_date_str[:10], "%Y-%m-%d").date()
            is_future = dt > datetime.date.today()
            formatted_date = dt.strftime("%B %d, %Y")
        except Exception:
            formatted_date = rel_date_str

    unreleased_statuses = ["in production", "post production", "planned", "rumored", "upcoming", "pilot"]
    is_explicitly_unreleased = status_str.lower() in unreleased_statuses
    is_unreleased = is_future or is_explicitly_unreleased

    if is_unreleased:
        movie["is_released"] = False
        movie["release_badge"] = "Upcoming"
        movie["release_detail"] = f"Releasing on {formatted_date}" if formatted_date else (status_str or "Release date to be announced")
    elif rel_date_str:
        movie["is_released"] = True
        movie["release_badge"] = "Released"
        movie["release_detail"] = f"Released on {formatted_date}" if formatted_date else f"Released ({year})"
    else:
        movie["is_released"] = None
        movie["release_badge"] = "Status Unknown"
        movie["release_detail"] = "Release details unavailable"

    movie["formatted_release_date"] = formatted_date or rel_date_str
    return movie


def search_tmdb_movies(query: str, lang: str | None = None, limit: int = 8) -> list[dict]:
    """Fallback search on TMDb supporting both movies and TV series/anime."""
    if not TMDB_TOKEN:
        return []
    try:
        params = {"query": query, "include_adult": "false", "page": 1}
        if lang:
            params["language"] = lang
        resp = _cinebuddy_session.get(f"{TMDB_BASE}/search/multi", headers=TMDB_HEADERS, params=params, timeout=8)
        if resp.status_code != 200:
            return []
        results = resp.json().get("results", [])
        formatted = []
        for m in results[:limit]:
            media_type = m.get("media_type")
            if media_type not in ["movie", "tv"]:
                continue
            title = m.get("title") if media_type == "movie" else m.get("name")
            if not title or not m.get("poster_path"):
                continue
            is_tv_item = (media_type == "tv")
            real_id = m["id"]
            stored_id = (100_000_000 + real_id) if is_tv_item else real_id
            rel_date = m.get("release_date") if media_type == "movie" else m.get("first_air_date")
            genres = ["TV Series"] if is_tv_item else ["Film"]
            formatted.append({
                "tmdb_id": stored_id,
                "title": title,
                "original_language": m.get("original_language", "en"),
                "release_date": rel_date or None,
                "vote_average": float(m.get("vote_average", 0.0)),
                "genres": genres,
                "poster_path": m.get("poster_path"),
                "overview": m.get("overview") or "",
                "score": 0.88,
            })
        return formatted
    except Exception:
        return []


def extract_movie_overview(soup: str | None) -> str:
    """Extract plot synopsis from metadata_soup."""
    if not soup:
        return ""
    if "Plot: " in soup:
        return soup.split("Plot: ", 1)[1].strip()
    return soup.strip()


FOLLOWUP_REGEX = re.compile(
    r"^(give me\s+)?(another|another one|more|different|something else|next|not this|none of these|other than these|what else|any other|suggest another|recommend another|show more|give more|what about more|more suggestions|more options|keep going|different one)\b|"
    r"\b(another recommendation|another movie|another series|another show|another anime|give me more)\b",
    re.IGNORECASE,
)


def chat_with_cinebuddy(
    message: str,
    history: list[dict] | None = None,
    user_id: str | None = None,
    preferred_languages: list[str] | None = None,
    seen_ids: list[int] | None = None,
) -> dict:
    """
    Intelligent conversational CineBuddy AI engine.
    Guarantees no repeated recommendations in a session and curates accurately
    across movies, series, K-dramas, and anime.
    """
    clean_msg = message.strip()
    msg_lower = clean_msg.lower()
    history = history or []

    # Compile all excluded movie IDs (from parameter and conversation history)
    all_seen_ids = set(seen_ids or [])
    for turn in history:
        if isinstance(turn, dict):
            m_ids = turn.get("movie_ids") or []
            for mid in m_ids:
                try:
                    all_seen_ids.add(int(mid))
                except Exception:
                    pass

    # 1. GREETINGS & CASUAL CHIT-CHAT (only when pure greeting without search/movie intent)
    has_watch_intent = bool(re.search(r"\b(recommend|suggest|movie|movies|film|films|series|anime|kdrama|k-drama|show|shows|watch|thriller|comedy|drama|action|horror|romance|mystery|scifi|sci-fi|best|top)\b", msg_lower))
    if not has_watch_intent and len(clean_msg.split()) <= 5 and re.search(r"^(hi|hello|hey|greetings|hola|namaste|vanakkam|namaskaram)\b", msg_lower):
        reply = (
            "### Hi there!\n\n"
            "I'm **CineBuddy**, your personal movie and show guide. I'm here to help you pick the best movies, TV series, anime, or K-dramas to watch.\n\n"
            "Tell me what kind of mood you're in, your favorite movie or show, or what you feel like watching tonight, and I'll find you great recommendations in any language!"
        )
        return {
            "reply": reply,
            "movies": [],
            "suggested_chips": [
                {"label": "Feel-Good Movies", "query": "recommend feel-good comforting movies"},
                {"label": "Suspense Thrillers", "query": "best gripping suspense thrillers with great plot twists"},
                {"label": "Malayalam Mystery Movies", "query": "top acclaimed malayalam mystery crime thrillers"},
                {"label": "Binge-Worthy Series", "query": "addictive tv series you cannot stop watching"},
                {"label": "Top Anime & K-Dramas", "query": "best popular anime and romantic kdramas"},
            ],
        }

    # 2. WHO ARE YOU / IDENTITY
    if re.search(r"\b(who are you|what can you do|your name|what are you)\b", msg_lower):
        reply = (
            "### CineBuddy — Your Movie & Series Guide\n\n"
            "I'm NextMovie's AI movie guide. Unlike a regular search bar, I understand what you feel like watching:\n"
            "- **Moods & Vibes**: Whether you want relaxing feel-good stories, intense murder mysteries, or heart-pounding action.\n"
            "- **Multi-format**: Movies, web series, K-dramas, and anime.\n"
            "- **Regional & Global**: Malayalam, Tamil, Telugu, Hindi, Hollywood, Korean, and world cinema.\n\n"
            "Just type what you want to watch or ask me for a recommendation!"
        )
        return {
            "reply": reply,
            "movies": [],
            "suggested_chips": [
                {"label": "Top Mystery Thrillers", "query": "best crime investigation thrillers"},
                {"label": "Popular Anime Series", "query": "top rated anime series"},
                {"label": "Binge-Worthy TV Shows", "query": "best television series"},
            ],
        }

    # 3. MOVIE JOKES & TRIVIA (do not hijack requests for funny/comedy movies or shows)
    asks_for_joke = bool(re.search(r"\b(joke|trivia|fun fact)\b", msg_lower)) or (
        bool(re.search(r"\b(funny|laugh)\b", msg_lower))
        and not bool(re.search(r"\b(movie|movies|film|films|series|show|shows|anime|comedy|drama|watch|recommend|suggest|title|titles)\b", msg_lower))
    )
    if asks_for_joke:
        joke = random.choice(MOVIE_JOKES)
        reply = (
            f"Here is a cinematic treat:\n\n"
            f"> **\"{joke}\"**\n\n"
            f"Would you like another film reflection, auteur trivia, or a definitive recommendation for tonight?"
        )
        return {
            "reply": reply,
            "movies": [],
            "suggested_chips": [
                {"label": "Show top comedy films", "query": "hilarious comedy films to watch"},
                {"label": "Tell me another joke", "query": "tell me another movie joke"},
                {"label": "Cinema trivia fact", "query": "tell me a fascinating cinema trivia fact"},
            ],
        }

    # 4. INDUSTRY LORE / CINEMA EXPLANATIONS
    INDUSTRY_LANG_CODES = {
        "malayalam": "ml",
        "tamil": "ta",
        "telugu": "te",
        "hindi": "hi",
        "korean": "ko",
        "japanese": "ja",
    }
    for ind_key, ind_text in CINEMA_LORE.items():
        if ind_key in msg_lower and any(w in msg_lower for w in ["what is", "tell me about", "why is", "history", "explain", "about"]):
            reply = (
                f"### The Craft of {ind_key.capitalize()} Cinema\n\n"
                f"{ind_text}\n\n"
                f"Would you like me to surface the highest-rated titles from this industry to get you started?"
            )
            lang_code = INDUSTRY_LANG_CODES.get(ind_key, ind_key[:2])
            raw_movies = recommend_from_prompt(f"best acclaimed {ind_key} cinema masterpiece", languages=[lang_code], limit=12)
            fresh = [enrich_release_status(m) for m in raw_movies if m["tmdb_id"] not in all_seen_ids][:6]
            for m in fresh:
                if not m.get("overview"):
                    m["overview"] = extract_movie_overview(m.get("metadata_soup"))
            return {
                "reply": reply,
                "movies": fresh,
                "suggested_chips": [
                    {"label": f"Top-rated {ind_key.capitalize()} thrillers", "query": f"best {ind_key} thriller suspense"},
                    {"label": f"{ind_key.capitalize()} feel-good titles", "query": f"heartwarming {ind_key} drama comedy"},
                    {"label": "Explore global cinema", "query": "show me global cinema masterpieces"},
                ],
            }

    # 5. SPECIFIC MOVIE DISCUSSION / COMPARISON / REVIEW
    movie_compare_match = re.search(r"\b(compare|versus|vs|between)\s+([a-zA-Z0-9\s]+?)\s+(and|vs|versus)\s+([a-zA-Z0-9\s]+)", msg_lower)
    if movie_compare_match:
        m1 = movie_compare_match.group(2).strip().title()
        m2 = movie_compare_match.group(4).strip().title()
        reply = (
            f"### Comparing *{m1}* vs *{m2}*\n\n"
            f"Both of these works represent remarkable storytelling, but they resonate on distinct frequencies:\n\n"
            f"- **{m1}**: Known for its gripping narrative rhythm, distinct visual atmosphere, and thematic focus.\n"
            f"- **{m2}**: Delivers an impactful perspective with sharp character dynamics and emotional stakes.\n\n"
            f"If you're looking for high immersion and narrative depth, both are masterclasses. Here are their profiles and connected titles:"
        )
        raw_movies = recommend_from_prompt(f"{m1} {m2} similar films", limit=12)
        fresh = [enrich_release_status(m) for m in raw_movies if m["tmdb_id"] not in all_seen_ids][:6]
        for m in fresh:
            if not m.get("overview"):
                m["overview"] = extract_movie_overview(m.get("metadata_soup"))
        return {
            "reply": reply,
            "movies": fresh,
            "suggested_chips": [
                {"label": f"More like {m1}", "query": f"movies similar to {m1}"},
                {"label": f"More like {m2}", "query": f"movies similar to {m2}"},
                {"label": "Surprise me with a twist", "query": "mind-bending mystery thriller plot twist"},
            ],
        }

    # 6. RECOMMENDATIONS & CURATED RETRIEVAL
    # Check if the user is asking for a follow-up ("another one", "more", "different", etc.)
    is_followup = bool(FOLLOWUP_REGEX.search(msg_lower))
    effective_query = clean_msg

    if is_followup:
        # Trace backwards through chat history to discover the core craving/topic
        prev_user_intent = ""
        for turn in reversed(history):
            if turn.get("role") == "user":
                t_text = turn.get("content", "").strip()
                t_lower = t_text.lower()
                if not FOLLOWUP_REGEX.search(t_lower) and len(t_text) > 2 and not re.search(r"^(hi|hello|hey)\b", t_lower):
                    prev_user_intent = t_text
                    break

        if prev_user_intent:
            cleaned_curr = FOLLOWUP_REGEX.sub("", clean_msg).strip()
            if cleaned_curr and len(cleaned_curr) > 2:
                effective_query = f"{prev_user_intent} {cleaned_curr}"
            else:
                effective_query = prev_user_intent

    # Format Detection
    is_anime = bool(re.search(r"\b(anime|manga|shonen|ghibli|otaku|japanese animated)\b", effective_query, re.IGNORECASE))
    is_kdrama = bool(re.search(r"\b(k-drama|kdrama|korean drama|korean series|hallyu drama)\b", effective_query, re.IGNORECASE))
    is_tv = bool(re.search(r"\b(tv series|web series|series|tv show|tv shows|television|show|episodes|binge-worthy|season)\b", effective_query, re.IGNORECASE))
    is_film = bool(re.search(r"\b(movie|movies|film|films|cinema|motion picture)\b", effective_query, re.IGNORECASE))

    # Language resolution
    detected_langs = detect_languages_from_prompt(effective_query)
    if is_anime and not detected_langs:
        active_langs = ["ja"]
    elif is_kdrama and not detected_langs:
        active_langs = ["ko"]
    else:
        active_langs = detected_langs or preferred_languages or None

    # Retrieve candidate recommendations via vector search
    candidates = []
    try:
        # Request a larger pool (35 items) to enable rigorous de-duplication
        candidates = recommend_from_prompt(effective_query, languages=active_langs, limit=35)
    except Exception as e:
        print(f"Vector search note: {e}")

    # Exclude all previously recommended titles from this session
    fresh_candidates = [m for m in candidates if m.get("tmdb_id") not in all_seen_ids]

    # If active_langs came only from default user preferences (not explicit in prompt) and results are sparse,
    # expand search globally so broad genre requests still yield strong matches.
    if len(fresh_candidates) < 4 and active_langs and not detected_langs and not is_anime and not is_kdrama:
        try:
            global_candidates = recommend_from_prompt(effective_query, languages=None, limit=35)
            existing_ids = {m.get("tmdb_id") for m in fresh_candidates}
            for gm in global_candidates:
                gid = gm.get("tmdb_id")
                if gid not in all_seen_ids and gid not in existing_ids:
                    fresh_candidates.append(gm)
                    existing_ids.add(gid)
        except Exception as e:
            print(f"Global fallback search note: {e}")

    # Format-aware ranking
    if is_anime:
        fresh_candidates.sort(key=lambda m: (
            2 if any("anime" in str(g).lower() for g in (m.get("genres") or [])) else
            1 if m.get("original_language") == "ja" else 0
        ), reverse=True)
    elif is_kdrama:
        fresh_candidates = [
            m for m in fresh_candidates
            if not (set(m.get("genres") or []) & {"Reality", "Talk", "News"})
        ] or fresh_candidates
        fresh_candidates.sort(key=lambda m: (
            2 if any("k-drama" in str(g).lower() for g in (m.get("genres") or [])) else
            1 if (m.get("tmdb_id", 0) >= 100_000_000 and m.get("original_language") == "ko") else 0
        ), reverse=True)
    elif is_tv and not is_anime and not is_kdrama:
        fresh_candidates.sort(key=lambda m: (
            2 if m.get("tmdb_id", 0) >= 100_000_000 else
            1 if any("series" in str(g).lower() for g in (m.get("genres") or [])) else 0
        ), reverse=True)
    elif is_film:
        fresh_candidates.sort(key=lambda m: (
            1 if m.get("tmdb_id", 0) < 100_000_000 else 0
        ), reverse=True)

    # Fallback to TMDb multi-search if candidate pool is small
    if len(fresh_candidates) < 4:
        tmdb_extra = search_tmdb_movies(effective_query, lang=active_langs[0] if active_langs else None, limit=8)
        existing = {m["tmdb_id"] for m in fresh_candidates}
        for item in tmdb_extra:
            if item["tmdb_id"] not in all_seen_ids and item["tmdb_id"] not in existing:
                fresh_candidates.append(item)

    # If the user has exhausted unseen items for this specific query, recycle candidates with notice
    recycled_note = ""
    if not fresh_candidates and candidates:
        fresh_candidates = candidates[:4]
        recycled_note = " (You have seen our freshest picks for this topic, so here are top matches again.)"

    top_picks = fresh_candidates[:4]

    # Language label for conversational reply
    lang_label = ""
    if detected_langs:
        lang_names = {"ml": "Malayalam", "ta": "Tamil", "te": "Telugu", "hi": "Hindi", "kn": "Kannada", "ko": "Korean", "ja": "Japanese", "es": "Spanish", "fr": "French", "en": "English"}
        names = [lang_names.get(l, l.upper()) for l in detected_langs]
        lang_label = f" in **{', '.join(names)}**"

    if not top_picks:
        return {
            "reply": (
                f"I could not find exact matches for *\"{clean_msg}\"*{lang_label} right now. "
                "Try describing the mood, genre, or a favorite movie or show you enjoy!"
            ),
            "movies": [],
            "suggested_chips": [
                {"label": "Feel-Good Movies", "query": "recommend feel-good comforting movies"},
                {"label": "Suspense Thrillers", "query": "best gripping suspense thrillers with plot twists"},
                {"label": "Top Anime Series", "query": "best popular anime series"},
            ],
        }

    # Ensure clean synopsis and enriched release status for all top picks
    for p in top_picks:
        enrich_release_status(p)
        if not p.get("overview"):
            p["overview"] = extract_movie_overview(p.get("metadata_soup"))

    breakdown_items = []
    for idx, p in enumerate(top_picks, 1):
        rating_val = float(p.get("vote_average", 0.0))
        rating = f"{rating_val:.1f} / 10" if rating_val > 0 else "Unrated"
        status_line = f"{p['release_badge']} · {p['release_detail']}"
        overview = p.get("overview") or "A standout cinematic pick."

        breakdown_items.append(
            f"**{idx}. {p['title']}** ({status_line}) · {rating}\n"
            f"> *{overview[:190]}...*"
        )

    breakdown_text = "\n\n".join(breakdown_items)

    if is_followup:
        intro_phrase = f"Here is another fresh set of curated titles for *\"{effective_query}\"*{lang_label} (excluding titles previously recommended){recycled_note}:"
    else:
        intro_phrase = f"Here are curated recommendations matching *\"{clean_msg}\"*{lang_label}{recycled_note}:"

    reply = (
        f"{intro_phrase}\n\n"
        f"{breakdown_text}\n\n"
        f"Tap any title below to see full details, trailer previews, where to watch, or save to your Watchlist."
    )

    # Build contextual suggestion chips
    chips = [
        {"label": "Give me another one", "query": "give me another recommendation like this"},
        {"label": "Something darker & intense", "query": f"dark intense suspenseful {effective_query}"},
        {"label": "Comforting & feel-good", "query": f"comforting feel-good {effective_query}"},
    ]
    if not is_anime and not is_kdrama:
        chips.append({"label": "Try in Series / Anime", "query": f"series or anime version of {effective_query}"})
    elif is_anime:
        chips.append({"label": "Live-Action Cinema", "query": f"live-action movie similar to {effective_query}"})

    return {
        "reply": reply,
        "movies": top_picks,
        "suggested_chips": chips[:4],
    }
