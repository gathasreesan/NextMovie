import os
import re
import time
import uuid
import requests
from dotenv import load_dotenv
from supabase import create_client

load_dotenv()

BASE = "https://nextmovie-hznw.onrender.com"
sb = create_client(os.environ["SUPABASE_URL"], os.environ["SUPABASE_SERVICE_KEY"])

print(f"=== AUDITING LIVE WEBSITE: {BASE} ===")

# 1. Health & Cold-Start Timing
t0 = time.time()
r_health = requests.get(f"{BASE}/health", timeout=60)
t_health = time.time() - t0
print(f"\n[1] /health -> HTTP {r_health.status_code} ({t_health:.2f}s)")
print("   ", r_health.json())

r_root = requests.get(f"{BASE}/", allow_redirects=False, timeout=15)
print(f"[1b] / -> HTTP {r_root.status_code} -> Location: {r_root.headers.get('location')}")

# 2. Frontend Assets & HTML/JS DOM Cross-Check
print("\n[2] Frontend Static Assets & DOM Wiring Check")
assets = ["index.html", "app.js", "css/base.css", "css/auth.css", "css/layout.css", "css/components.css"]
contents = {}
for a in assets:
    r = requests.get(f"{BASE}/app/{a}", timeout=20)
    print(f"    /app/{a} -> HTTP {r.status_code} ({len(r.text)} chars)")
    assert r.status_code == 200
    contents[a] = r.text

html_ids = set(re.findall(r'id=["\']([^"\']+)["\']', contents["index.html"]))
js_get_ids = set(re.findall(r'getElementById\(["\']([^"\']+)["\']\)', contents["app.js"]))
missing_ids = [i for i in sorted(js_get_ids) if i not in html_ids and "${" not in i]
print(f"    HTML IDs: {len(html_ids)} | JS getElementById refs: {len(js_get_ids)} | Missing static IDs: {missing_ids}")

# 3. Explore Catalog & Multi-Format Filtering
print("\n[3] Explore Catalog & Filters")
queries = [
    ("All Popular", "/movies/browse?langs=all&format_type=all&sort_by=popularity&limit=6&page=1"),
    ("Malayalam Films", "/movies/browse?langs=ml&format_type=movie&sort_by=vote_average&limit=6&page=1"),
    ("Anime Series/Films", "/movies/browse?langs=all&format_type=anime&sort_by=popularity&limit=6&page=1"),
    ("K-Dramas", "/movies/browse?langs=all&format_type=kdrama&sort_by=popularity&limit=6&page=1"),
    ("Sci-Fi Series", "/movies/browse?langs=all&format_type=series&genre=Science%20Fiction&limit=6&page=1"),
    ("Search 'Drishyam'", "/movies/browse?search=Drishyam&limit=6&page=1"),
]
for label, ep in queries:
    r = requests.get(BASE + ep, timeout=20)
    data = r.json()
    res = data.get("results", [])
    sample = [(m["title"], m.get("release_badge"), (m.get("genres") or [])[:2]) for m in res[:3]]
    print(f"    {label} -> HTTP {r.status_code} | count={len(res)} | sample={sample}")

# 4. Quick Matchmaker (/recommend/guided) & Regeneration
print("\n[4] Quick Matchmaker & Regeneration")
seen = []
for step in range(1, 3):
    r = requests.post(f"{BASE}/recommend/guided", json={
        "mood": "Edge-of-seat gripping suspense thriller",
        "language": "ml",
        "company": "watching alone",
        "format": "movie",
        "exclude_ids": seen,
    }, timeout=25)
    d = r.json()
    pm = d["primary_match"]
    seen.append(pm["tmdb_id"])
    print(f"    Pick {step}: {pm['title']} ({pm.get('release_badge')}) | runners_up={len(d.get('runners_up', []))} | rationale_ok={bool(d.get('rationale'))}")

r_anime = requests.post(f"{BASE}/recommend/guided", json={
    "mood": "High-octane exciting action adventure",
    "language": "ja",
    "company": "watching alone",
    "format": "anime",
    "exclude_ids": [],
}, timeout=25).json()
print(f"    Anime Pick: {r_anime['primary_match']['title']} | genres={r_anime['primary_match'].get('genres')}")

# 5. CineBuddy Chat & Follow-up De-duplication
print("\n[5] CineBuddy Chat Scenarios")
r_hi = requests.post(f"{BASE}/chat", json={"message": "hi", "history": [], "seen_ids": []}, timeout=20).json()
print(f"    Greeting 'hi' -> movies={len(r_hi['movies'])}, chips={len(r_hi['suggested_chips'])}")

r_com = requests.post(f"{BASE}/chat", json={"message": "recommend a funny comedy movie", "history": [], "preferred_languages": ["en"], "seen_ids": []}, timeout=25).json()
com_ids = [m["tmdb_id"] for m in r_com["movies"]]
print(f"    Funny Comedy -> {[m['title'] for m in r_com['movies']]}")

r_more = requests.post(f"{BASE}/chat", json={
    "message": "give me another one",
    "history": [{"role": "user", "content": "recommend a funny comedy movie"}, {"role": "assistant", "content": r_com["reply"]}],
    "preferred_languages": ["en"],
    "seen_ids": com_ids,
}, timeout=25).json()
more_ids = [m["tmdb_id"] for m in r_more["movies"]]
overlap = set(com_ids) & set(more_ids)
print(f"    Follow-up 'give me another one' -> {[m['title'] for m in r_more['movies']]} | overlap={overlap}")

r_ml = requests.post(f"{BASE}/chat", json={"message": "Hi, suggest top malayalam mystery thriller", "history": [], "seen_ids": []}, timeout=25).json()
print(f"    Greeting + Malayalam Thriller -> {[m['title'] for m in r_ml['movies']]}")

# 6. Movie Details Drawer & Similar Titles (Movie + TV + Upcoming)
print("\n[6] Movie Details Drawer & Upcoming Check")
for mid, label in [(603, "The Matrix (Released Movie)"), (100066732, "Stranger Things (TV Series)"), (1003598, "Avengers: Secret Wars (Upcoming)")]:
    d = requests.get(f"{BASE}/movies/details/{mid}", timeout=20).json()
    print(f"    {label} -> {d.get('title')} | status={d.get('release_badge')} ({d.get('release_detail')}) | genres={d.get('genres')[:3]} | trailer={bool(d.get('trailer_key'))} | OTT={d.get('watch_providers')}")

r_sim = requests.get(f"{BASE}/recommend/similar/100066732?limit=4", timeout=20)
print(f"    Similar to Stranger Things -> HTTP {r_sim.status_code} | {[m['title'] for m in r_sim.json().get('results', [])]}")

# 7. Registered User Auth, Token Security, Deck, Watchlist, Password Change & Cleanup
print("\n[7] End-to-End Authenticated User Journey (with cleanup)")
uname = f"audit_{uuid.uuid4().hex[:8]}"
pw1 = "AuditPass1!"
pw2 = "AuditPass2@"
uid = None
try:
    r_su = requests.post(f"{BASE}/auth/signup", json={"username": uname, "password": pw1}, timeout=20)
    su = r_su.json()
    uid = su["user_id"]
    tok = su["access_token"]
    hdr = {"Authorization": f"Bearer {tok}"}
    print(f"    Signup -> HTTP {r_su.status_code}, token_issued={bool(tok)}, needs_onboarding={su['needs_onboarding']}")

    # Unauthenticated check
    r_unauth = requests.get(f"{BASE}/users/{uid}/watchlist", timeout=15)
    print(f"    Unauth Watchlist Guard -> HTTP {r_unauth.status_code}")

    # Onboarding
    onb = requests.get(f"{BASE}/movies/onboarding?limit=12", timeout=15).json()["results"]
    picks = [m["tmdb_id"] for m in onb[:3]]
    r_pref = requests.post(f"{BASE}/users/{uid}/preferences", headers=hdr, json={
        "preferred_languages": ["en", "ml"], "vibes": ["mind_bending"], "liked_tmdb_ids": picks
    }, timeout=20)
    print(f"    Save Onboarding -> HTTP {r_pref.status_code}, taste_ready={r_pref.json().get('taste_ready')}")

    # Watchlist cleanliness
    wl0 = requests.get(f"{BASE}/users/{uid}/watchlist", headers=hdr, timeout=15).json()["results"]
    print(f"    Watchlist after onboarding -> count={len(wl0)}")

    # Swipe Deck
    deck = requests.get(f"{BASE}/deck/candidates?user_id={uid}&limit=5", headers=hdr, timeout=20).json()["candidates"]
    requests.post(f"{BASE}/deck/swipe", headers=hdr, json={"user_id": uid, "tmdb_id": deck[0]["tmdb_id"], "action": "approve"}, timeout=15)
    wl1 = requests.get(f"{BASE}/users/{uid}/watchlist", headers=hdr, timeout=15).json()["results"]
    print(f"    Swipe Deck -> loaded {len(deck)} cards, approved 1, watchlist count={len(wl1)}")

    # Explicit Watchlist Add & Remove
    requests.post(f"{BASE}/deck/swipe", headers=hdr, json={"user_id": uid, "tmdb_id": 603, "action": "watchlist"}, timeout=15)
    wl2 = requests.get(f"{BASE}/users/{uid}/watchlist", headers=hdr, timeout=15).json()["results"]
    requests.delete(f"{BASE}/users/{uid}/interactions/603", headers=hdr, timeout=15)
    wl3 = requests.get(f"{BASE}/users/{uid}/watchlist", headers=hdr, timeout=15).json()["results"]
    print(f"    Watchlist Save/Remove -> after_add={len(wl2)}, after_delete={len(wl3)}")

    # Password Change & Re-login
    r_cp = requests.post(f"{BASE}/auth/change-password", headers=hdr, json={"user_id": uid, "current_password": pw1, "new_password": pw2}, timeout=15)
    r_old = requests.post(f"{BASE}/auth/login", json={"username": uname, "password": pw1}, timeout=15)
    r_new = requests.post(f"{BASE}/auth/login", json={"username": uname, "password": pw2}, timeout=15)
    print(f"    Password Change -> update={r_cp.status_code}, old_login={r_old.status_code}, new_login={r_new.status_code}")

finally:
    if uid:
        sb.table("user_interactions").delete().eq("user_id", uid).execute()
        sb.table("users").delete().eq("id", uid).execute()
        print(f"    Cleaned up temporary audit user {uname} ({uid})")

print("\n=== LIVE WEBSITE AUDIT COMPLETE ===")
