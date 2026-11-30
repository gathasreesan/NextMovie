# NextMovie

NextMovie is an intelligent movie and TV recommendation platform designed to help users quickly decide what to watch. Instead of acting like a video-streaming site with overwhelming walls of posters, NextMovie uses machine learning, semantic search, and an interactive AI guide to deliver personalized suggestions based on your mood, language preferences, and viewing setting.

---

## 1. What Problem Does NextMovie Solve?

When people sit down to watch something, they often spend 20 to 30 minutes endlessly scrolling through streaming apps without deciding on a title (known as "decision fatigue"). 

NextMovie solves this by:
- Putting recommendations first instead of endless rows of posters.
- Learning user taste through quick 1-click inputs and rapid Tinder-style swipe decks.
- Supporting movies, TV web series, K-dramas, and anime across Indian regional industries (Malayalam, Tamil, Telugu, Hindi, Kannada) and world cinema (Korean, Japanese, European, and Hollywood).
- Telling users whether a movie or show is already released or upcoming, including exact release dates.
- Preventing repetitive suggestions through intelligent session-wide de-duplication.
- Showing users exactly where each title is streaming (Netflix, Prime Video, Disney+ Hotstar, etc.) and providing official trailers.
- Protecting user privacy with isolated taste profiles, watchlists, and password security.

---

## 2. Key Features

- **Strict Authentication Gate**: Clean, minimal sign-in and sign-up screen with username and password. Unauthenticated users cannot view workspace content. Guest users can explore through a restricted instant demo mode.
- **Account Security & Password Change**: Authenticated users can change their password at any time via the sidebar footer settings menu. The system validates the existing password before updating credentials with salted SHA-256 hashing.
- **Post-Signup Taste Setup**: A quick 3-step setup wizard after signup where users select their preferred languages, favorite story vibes, and 3 to 5 reference titles. These selections train the AI taste model without cluttering the user's personal watchlist.
- **Decision Matchmaker**: A 4-step quick decision tool (Mood, Language, Watching With, Format). If a user does not like a recommendation, clicking "Get Another Match" instantly produces a new, distinct recommendation.
- **CineBuddy AI Guide (De-duplicated & Curated)**: A friendly conversational assistant that understands natural English requests (for example, "gripping mystery with plot twists" or "top romantic anime series") and provides instant recommendations with reasons and clickable cards. CineBuddy tracks session history and previously surfaced movie IDs, guaranteeing that follow-up prompts (such as "give me another one" or "something else") never repeat previously recommended titles.
- **Release Status & Release Date Tracking**: Every movie, series, and anime clearly indicates whether it is already released or upcoming. For upcoming titles, the system displays an "Upcoming" pill and the scheduled release date (for example, "Releasing on December 15, 2027"). For released titles, it displays "Released" with the original air or premiere date.
- **Expanded Multi-Format Catalog**: Over 4,800 curated titles across feature films, global television series, Indian web series, K-dramas, and Japanese anime, with over 4,000 titles indexed with 1024-dimensional semantic embeddings.
- **Match With Your Film (Swipe Deck)**: A flashcard deck where users can swipe right to approve or swipe left to pass. Every action continuously updates the user's taste vector in the background without automatically adding unrequested items to the personal watchlist.
- **Genre Pill System**: Multi-genre badges (such as Crime, Thriller, Drama, Anime, TV Series) are prominently displayed on all cards, search results, and the details drawer.
- **Where to Watch (OTT Providers) & Trailers**: The details drawer displays streaming platform availability (Netflix, Prime Video, Hotstar, Zee5, Sony LIV, etc.) and embedded official YouTube trailers.
- **Saved Watchlist with Easy Sorting**: 1-click sorting pills (Recently Added, Highest Rated, Title A to Z, Release Year), direction toggle, real-time search, and list folders (Watch Tonight, Weekend Watch, Favorites).
- **Secondary Catalog Explorer**: Deep catalog browsing filtered by regional industry, format (Movies, TV Shows, Anime, K-Dramas), genre, IMDb rating, and release status.
- **Minimisable Side Panel**: A 1-click toggle button on the sidebar header collapses the side navigation into a compact icon rail (72px), giving more screen real estate to the recommendations and catalog while persisting your layout preference.

---

## 3. Technology Stack

- **Frontend**: Single-Page Application (SPA) built with clean HTML5, modular CSS3 (custom dark theme), and vanilla JavaScript. No heavy frontend build steps required.
- **Backend API**: Python with FastAPI and Uvicorn for asynchronous endpoints.
- **Machine Learning**: 
  - Sentence-Transformers (`BAAI/bge-m3`) multilingual embedding model generating 1024-dimensional vectors.
  - Cosine similarity ranking and mathematical user taste vectors.
  - NumPy for fast vector calculations.
- **Database & Data Sources**: 
  - Supabase (PostgreSQL with pgvector) for cloud storage of movies, metadata, and user interactions.
  - The Movie Database (TMDb) API for live metadata, cast, crew, trailers, release status, and streaming provider data.

---

## 4. Project Structure and File Breakdown

```
NextMovie/
│
├── api/                           # Backend API server
│   ├── auth_store.py              # User authentication, password hashing, and credentials storage
│   └── main.py                    # FastAPI application, route endpoints, release status enrichment, and business logic
│
├── ml/                            # Machine learning and recommendation algorithms
│   ├── encoder.py                 # Generates 1024-d text embeddings using BAAI/bge-m3
│   ├── recommender.py             # Vector similarity search and reranking engine
│   ├── taste_profile.py           # Calculates dynamic user taste vectors from user interactions
│   └── cinebuddy.py               # Conversational AI guide with session de-duplication, format ranking, and release tracking
│
├── ingestion/                     # Data fetching and database population
│   ├── auto_sync.py               # Automated 12-hour TMDB sync, embedding pass, and Render warm ping
│   ├── expand_catalog.py          # Multi-format catalog expansion (Anime, K-dramas, Web Series, Regional Cinema)
│   ├── daily_sync.py              # Daily automated pipeline to ingest new TMDb titles
│   ├── backfill.py                # Initial catalog seeding script
│   ├── backfill_rich_languages.py # Ingestion for Indian regional languages and world cinema
│   ├── backfill_series_anime.py   # Ingestion for TV web series, K-dramas, and anime
│   └── topup_tamil.py             # Dedicated catalog enrichment for Tamil cinema
│
├── web/                           # Frontend user interface (Modular Architecture)
│   ├── index.html                 # Clean semantic HTML markup structure
│   ├── styles.css                 # Central stylesheet entry point
│   ├── app.js                     # Client-side routing, API communication, release status parsing, and state logic
│   └── css/                       # Modular CSS element stylesheets
│       ├── base.css               # Design tokens, typography, buttons, inputs, badges, status indicators, scrollbars
│       ├── auth.css               # Minimal auth gate card and post-login setup wizard
│       ├── layout.css             # App shell, collapsible sidebar rail, top bar, responsive layouts
│       └── components.css         # CineBuddy, Matchmaker, Swipe Deck, catalog grid, drawer, modals
│
├── data/                          # Local data storage
│   └── auth_credentials.json      # Saved user accounts and credentials
│
├── scratch/                       # Test and verification scripts
│   ├── test_all_user_personas.py  # 13-test automated regression and multi-user persona test suite
│   ├── test_release_and_cinebuddy.py # Verification for release status detection and CineBuddy de-duplication
│   └── test_debug_fixes.py        # Edge-case verification for intent routing, genre synonyms, TV fallbacks, and FK safety
│
├── .env                           # Environment variables and API keys
├── .gitignore                     # Git ignore rules
├── requirements.txt               # Python package dependencies
└── README.md                      # Project documentation and guide
```

### Detailed File Guide

#### Backend (`api/`)
- `api/main.py`: The central FastAPI backend. It defines all REST API routes: user authentication, password change, preference saving, Decision Matchmaker suggestions, CineBuddy chat, swipe deck queues, catalog searching, details enrichment (including status and exact release date), and saved watchlists.
- `api/auth_store.py`: Handles secure user registration, password verification, and password updates using PBKDF2 HMAC-SHA256 with cryptographic salt.

#### Machine Learning (`ml/`)
- `ml/encoder.py`: Loads the multilingual `BAAI/bge-m3` machine learning model to transform movie plots, genres, and metadata into dense 1024-dimensional mathematical vectors.
- `ml/recommender.py`: Takes a search query or taste vector, computes cosine similarity against the database, filters by language and format, and returns ranked recommendation candidates.
- `ml/taste_profile.py`: Tracks how a user interacts with the app (likes, passes, watchlist saves, onboarding seeds) and ensures external TMDb titles exist in the database before logging interactions. It recalculates a custom 1024-dimensional vector that represents that specific user's evolving taste.
- `ml/cinebuddy.py`: The brain of the CineBuddy conversational guide. It tracks previously recommended IDs to prevent duplicates, identifies user cravings and follow-up requests ("another one", "something else"), filters by format (films, series, anime, K-dramas), and enriches each title with release status and exact dates.

#### Data Ingestion (`ingestion/`)
- `ingestion/auto_sync.py`: Scheduled pipeline run via GitHub Actions every 12 hours (`.github/workflows/auto-update-movies.yml`) to pull newly released, upcoming, trending, and now-playing movies from TMDb, generate `BAAI/bge-m3` embeddings in batches of 32, and warm-ping the live Render deployment.
- `ingestion/expand_catalog.py`: Connects to TMDb to ingest high-volume anime, K-dramas, Indian series, and global cinema with unique ID offsets, and triggers BGE-M3 vector generation.
- `ingestion/daily_sync.py`: Connects to TMDb to pull the latest releases, generates metadata text soups, encodes them into vectors, and saves them to the Supabase database.
- `ingestion/backfill.py` & `ingestion/backfill_rich_languages.py`: Seeds the database with thousands of popular, high-rated movies across English, Malayalam, Tamil, Telugu, Hindi, Korean, and Japanese.
- `ingestion/backfill_series_anime.py`: Pulls popular television shows, K-dramas, and anime so the catalog is not limited to movies.
- `ingestion/topup_tamil.py`: Ingests top Tamil cinema classics and modern releases.

#### Frontend (`web/`)
- `web/index.html`: Clean, semantic HTML skeleton defining the app views (Authentication, Post-Login Setup, CineBuddy, Swipe Deck, Catalog Explorer, Saved Watchlist, and Modals).
- `web/styles.css`: Central stylesheet linking all modular CSS elements together.
- `web/css/base.css`: Design tokens (CSS custom properties), typography, global button styles, release badges, status indicator dots, form controls, and scrollbars.
- `web/css/auth.css`: Styling for the minimal auth gate card and the 3-step post-login preference calibration wizard.
- `web/css/layout.css`: Structural layout styles for the main app shell, desktop collapsible sidebar, compact icon rail, top bar, and mobile navigation.
- `web/css/components.css`: Styling for interactive elements: Decision Matchmaker, CineBuddy chat, Swipe Deck cards, catalog grids, watchlist controls, and the title details drawer with release status banners.
- `web/app.js`: All client-side JavaScript logic: authentication handling, setup wizard persistence, Matchmaker regeneration, CineBuddy conversation state with `cineBuddySeenIds`, Tinder-style swiping, catalog filtering, release date formatting, details drawer, and user session management.

---

## 5. How Recommendations Work (Simple Explanation)

If you need to explain how NextMovie works to anyone:

1. **Movie Text to Numbers (Embeddings)**:
   Every movie and show in the database has a "metadata soup" combining its title, storyline summary, genres, director, and cast. A machine learning model (`bge-m3`) converts this text into a list of 1,024 numbers called an "embedding". Movies with similar themes end up having numbers that are mathematically close to each other.

2. **Matching Your Request**:
   When you pick options in the Matchmaker (e.g., "Feel-Good" in "Malayalam") or type a message to CineBuddy, that request is also converted into 1,024 numbers. The system calculates the angle between your request and every movie (Cosine Similarity) and instantly returns the closest matches.

3. **Learning Your Personal Taste**:
   When you approve movies in the Swipe Deck, save titles, or complete onboarding, NextMovie takes the embeddings of those movies and combines them into your personal **Taste Vector**. Over time, your recommendations become tailored to your exact taste.

4. **Regeneration Without Repeats**:
   When you ask CineBuddy for "another one" or click "Get Another Match" in the Matchmaker, NextMovie excludes the IDs of titles you have already seen in that session, ensuring you always discover something new.

5. **Release Status and Date Transparency**:
   Before showing a title, NextMovie checks its release date and production status against current time. If a title is unreleased, it tells the user "Upcoming" with the exact scheduled date so users know whether they can watch it right now or wait for its release.

6. **Clean Watchlist Separation**:
   Titles swiped right or picked during onboarding calibrate the AI taste model in the database but do not clutter your personal watchlist. A movie is only saved to your watchlist when you explicitly click "Save to Watchlist".

---

## 6. Automated Testing and Verification

NextMovie includes automated test suites to verify that all features work without errors:

1. **Multi-User Persona Test Suite (`scratch/test_all_user_personas.py`)**:
   Runs 13 end-to-end tests across signup, onboarding, taste vector calculation, watchlist isolation, password security, Matchmaker regeneration, swipe deck taste isolation, user session isolation, CineBuddy chat, and details drawer OTT availability.

2. **Release Status & CineBuddy De-duplication Test Suite (`scratch/test_release_and_cinebuddy.py`)**:
   Verifies:
   - Released title detection and date formatting.
   - Upcoming title detection with future release dates.
   - CineBuddy conversational recommendations.
   - Strict zero-overlap de-duplication across multi-turn follow-ups ("give me another one").
   - Curated format-specific retrieval for anime and series.

3. **Edge-Case Debug & Integrity Test Suite (`scratch/test_debug_fixes.py`)**:
   Verifies:
   - CineBuddy routing accuracy for comedy/funny movie queries, greeting+recommendation prompts, and Malayalam industry lore.
   - Explore catalog genre synonyms (e.g., matching both Sci-Fi movies and Sci-Fi & Fantasy TV series) and null-safe date sorting.
   - TV series and anime similarity fallback (`/recommend/similar/{tmdb_id}` for IDs >= 100,000,000).
   - Safe watchlist bookmarking for external TMDb titles not previously seeded in the database.

To run the automated tests:
```bash
# Multi-user persona and security regression tests:
.\.venv\Scripts\python.exe scratch\test_all_user_personas.py

# Release status and CineBuddy de-duplication tests:
.\.venv\Scripts\python.exe scratch\test_release_and_cinebuddy.py

# Edge-case debug verification tests:
.\.venv\Scripts\python.exe scratch\test_debug_fixes.py
```

---

## 7. How to Run the Project Locally

### Prerequisites
- Python 3.10 or higher
- A TMDb API Read Access Token (free on themoviedb.org)
- A Supabase project URL and Service Key

### Step 1: Clone the Repository
```bash
git clone https://github.com/gathasreesan/NextMovie.git
cd NextMovie
```

### Step 2: Create and Activate Virtual Environment
```bash
python -m venv .venv

# On Windows (PowerShell):
.\.venv\Scripts\Activate.ps1

# On macOS/Linux:
source .venv/bin/activate
```

### Step 3: Install Dependencies
```bash
pip install -r requirements.txt
```

### Step 4: Configure Environment Variables
Create a file named `.env` in the root directory:
```env
TMDB_READ_ACCESS_TOKEN=your_tmdb_bearer_token_here
SUPABASE_URL=your_supabase_project_url_here
SUPABASE_SERVICE_KEY=your_supabase_service_role_key_here
```

### Step 5: Start the Backend Server
```bash
uvicorn api.main:app --port 8000 --reload
```
The backend API will start at `http://127.0.0.1:8000`.

### Step 6: Open the Web Application
Open your browser and navigate to:
```
http://127.0.0.1:8000/app/index.html
```
You can sign up for a new account or click **"Explore Restricted Demo Mode"** to preview the application immediately.

---

## 8. Free Cloud Deployment Guide (No Docker Required)

NextMovie is ready for **100% free hosting** on **Render Free (512 MB Native Python, $0/month)** via [render.yaml](file:///C:/Users/gatha/NextMovie/render.yaml) and [requirements-free.txt](file:///C:/Users/gatha/NextMovie/requirements-free.txt).

### 1. Supabase Persistent Password Storage (Recommended Once)
Run this once in your **Supabase SQL Editor** so user passwords are stored permanently in PostgreSQL instead of local disk:
```sql
ALTER TABLE users
ADD COLUMN IF NOT EXISTS password_hash text,
ADD COLUMN IF NOT EXISTS password_salt text;
```

### 2. Free Native Python Deployment on Render ($0/month)
1. Push your GitHub repository (`gathasreesan/NextMovie`).
2. Sign in to **render.com** (free account) -> click **New + -> Blueprint** (or **Web Service**), and connect your GitHub repository.
3. Render automatically reads [render.yaml](file:///C:/Users/gatha/NextMovie/render.yaml):
   - **Runtime**: Native Python 3.11 (no Docker needed)
   - **Build Command**: `pip install -r requirements-free.txt` (skips heavy ~3 GB PyTorch downloads so it stays well within 512 MB RAM)
   - **Start Command**: `uvicorn api.main:app --host 0.0.0.0 --port $PORT`
   - **Embedding Mode**: `EMBEDDING_BACKEND=lightweight` (uses zero-ML keyword/genre/language scoring cleanly on 512 MB free RAM)
4. Enter your secret environment variables when prompted:
   - `TMDB_READ_ACCESS_TOKEN`
   - `SUPABASE_URL`
   - `SUPABASE_SERVICE_KEY`
5. Click **Deploy** and open `https://<your-service>.onrender.com/app/index.html`.

### 3. Environment Variables Reference
- `TMDB_READ_ACCESS_TOKEN`, `SUPABASE_URL`, `SUPABASE_SERVICE_KEY`: Required data and metadata credentials.
- `SESSION_SECRET`: Long random string used to sign Bearer session tokens (auto-generated by `render.yaml`).
- `ENV`: Set to `production` in cloud deployments.
- `EMBEDDING_BACKEND`:
  - `lightweight`: Zero-PyTorch mode (~70 MB RAM), built specifically for 512 MB free tiers like Render Free.
  - `local`: Uses `BAAI/bge-m3` locally (recommended on your PC or high-RAM servers).
  - `hf_api`: Calls Hugging Face Inference API remotely using `HF_API_TOKEN` (requires active HF Inference credits).
- `ALLOWED_ORIGINS`: Optional comma-separated allowed origins (defaults to `*`).

### 4. Pre-Push Git Safety
Ensure local auth credentials are never tracked in Git:
```bash
git rm --cached data/auth_credentials.json
```
