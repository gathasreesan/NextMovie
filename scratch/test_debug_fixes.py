import os
import uuid
import requests

API_BASE = os.environ.get("API_BASE", "http://127.0.0.1:8000")

print("=== 1. Static Frontend Assets & Double CSS Check ===")
for asset in ["index.html", "app.js", "css/base.css", "css/auth.css", "css/layout.css", "css/components.css"]:
    r = requests.get(f"{API_BASE}/app/{asset}", timeout=5)
    assert r.status_code == 200, f"Asset {asset} returned {r.status_code}"
html = requests.get(f"{API_BASE}/app/index.html", timeout=5).text
assert 'href="styles.css"' not in html, "Redundant styles.css link still present in index.html!"
print("  Passed: All 6 static assets load (HTTP 200) and redundant styles.css link removed.")

print("\n=== 2. CineBuddy Intent Routing Fixes ===")
# 2a. Funny movie should recommend comedy films, NOT return a joke
r_funny = requests.post(f"{API_BASE}/chat", json={
    "message": "recommend a funny movie that makes me laugh",
    "history": [],
    "preferred_languages": ["en"],
    "seen_ids": []
}, timeout=20).json()
assert len(r_funny.get("movies", [])) > 0, f"Funny movie request hijacked by joke handler! Reply: {r_funny.get('reply')}"
print(f"  Passed: Funny movie prompt returned {len(r_funny['movies'])} comedy titles (not a joke).")

# 2b. Actual joke request still returns a joke
r_joke = requests.post(f"{API_BASE}/chat", json={
    "message": "tell me a movie joke",
    "history": [],
    "preferred_languages": ["en"],
    "seen_ids": []
}, timeout=15).json()
assert len(r_joke.get("movies", [])) == 0 and ">" in r_joke.get("reply", ""), "Explicit joke request did not return a joke!"
print("  Passed: Explicit joke prompt still returns cinema joke.")

# 2c. Greeting prefix + recommendation intent ("Hi recommend a thriller")
r_hi = requests.post(f"{API_BASE}/chat", json={
    "message": "Hi, recommend me a Malayalam thriller movie",
    "history": [],
    "preferred_languages": ["en"],
    "seen_ids": []
}, timeout=20).json()
assert len(r_hi.get("movies", [])) > 0, f"Greeting prefix intercepted recommendation! Reply: {r_hi.get('reply')}"
print(f"  Passed: 'Hi, recommend...' routed properly to recommendations ({len(r_hi['movies'])} titles).")

# 2d. Malayalam lore language code ('ml', not 'ma')
r_lore = requests.post(f"{API_BASE}/chat", json={
    "message": "tell me about malayalam cinema",
    "history": [],
    "preferred_languages": ["en"],
    "seen_ids": []
}, timeout=20).json()
assert len(r_lore.get("movies", [])) > 0, f"Malayalam lore returned 0 movies (language code bug)! Reply: {r_lore.get('reply')}"
print(f"  Passed: Malayalam cinema lore returned {len(r_lore['movies'])} Malayalam titles.")

print("\n=== 3. Browse Catalog Genre Synonyms & Release Date Sort ===")
# 3a. Sci-Fi genre should return both movies and TV/Sci-Fi & Fantasy series
r_scifi = requests.get(f"{API_BASE}/movies/browse?genre=Science%20Fiction&format_type=series&limit=10", timeout=10)
assert r_scifi.status_code == 200
scifi_series = r_scifi.json().get("results", [])
assert len(scifi_series) > 0, "Sci-Fi filter returned 0 TV series (missing 'Sci-Fi & Fantasy' overlap)!"
assert all("release_badge" in item for item in scifi_series), "Missing release_badge in browse results!"
print(f"  Passed: Sci-Fi filter matched {len(scifi_series)} TV series with release status metadata.")

# 3b. Newest first sort should NOT put null release_dates first
r_newest = requests.get(f"{API_BASE}/movies/browse?sort_by=release_date&limit=10", timeout=10).json()["results"]
assert r_newest[0].get("release_date") is not None, "Null release_date floated to top of Newest First sort!"
print(f"  Passed: Newest First sort starts cleanly with {r_newest[0]['title']} ({r_newest[0]['release_date']}).")

print("\n=== 4. Similar Recommendations for TV Series / Anime (ID >= 100M) ===")
# Pick Stranger Things (100066732) or One Piece (100037854) or an uncached TV ID (100001399)
r_sim_tv = requests.get(f"{API_BASE}/recommend/similar/100066732?limit=5", timeout=15)
assert r_sim_tv.status_code == 200, f"Similar TV failed: {r_sim_tv.status_code} {r_sim_tv.text}"
assert len(r_sim_tv.json().get("results", [])) > 0
print(f"  Passed: Similar recommendations for TV series ID 100066732 returned {len(r_sim_tv.json()['results'])} titles.")

# Also test TMDb fallback with a real TV ID not in local DB or rare TV ID
r_sim_fallback = requests.get(f"{API_BASE}/recommend/similar/100001396?limit=5", timeout=15)
assert r_sim_fallback.status_code == 200, f"Similar TV fallback failed: {r_sim_fallback.status_code} {r_sim_fallback.text}"
assert len(r_sim_fallback.json().get("results", [])) > 0
assert all(item.get("title") for item in r_sim_fallback.json()["results"]), "TV fallback returned empty titles!"
print(f"  Passed: TV TMDb fallback returned {len(r_sim_fallback.json()['results'])} titled TV shows (e.g. {r_sim_fallback.json()['results'][0]['title']}).")

print("\n=== 5. External Uncached Movie Watchlist Foreign-Key Safety ===")
uname = f"dbguser_{uuid.uuid4().hex[:6]}"
u_res = requests.post(f"{API_BASE}/auth/signup", json={"username": uname, "password": "secret123"}, timeout=10).json()
uid = u_res["user_id"]
token = u_res["access_token"]
auth_headers = {"Authorization": f"Bearer {token}"}
res_save = requests.post(f"{API_BASE}/deck/swipe", json={"user_id": uid, "tmdb_id": 140607, "action": "watchlist"}, headers=auth_headers, timeout=15)
assert res_save.status_code == 200, f"Saving uncached movie failed: {res_save.status_code} {res_save.text}"
wl = requests.get(f"{API_BASE}/users/{uid}/watchlist", headers=auth_headers, timeout=10).json()
assert any(m["tmdb_id"] == 140607 for m in wl["results"]), "Saved external title missing from watchlist!"
print("  Passed: External/uncached TMDb title saved safely to watchlist without foreign-key error.")

print("\n=== 6. Guided Decision Matchmaker Runners-Up & Release Enrichment ===")
g_res = requests.post(f"{API_BASE}/recommend/guided", json={
    "user_id": uid,
    "mood": "Edge-of-seat gripping suspense thriller",
    "language": "ml",
    "company": "watching alone",
    "format": "movie",
    "exclude_ids": []
}, timeout=20)
assert g_res.status_code == 200
gd = g_res.json()
assert "release_badge" in gd["primary_match"], "Guided primary_match missing release_badge!"
assert len(gd.get("runners_up", [])) > 0, "Guided matchmaker missing runners_up!"
print(f"  Passed: Guided Matchmaker returned '{gd['primary_match']['title']}' ({gd['primary_match']['release_badge']}) + {len(gd['runners_up'])} runners-up.")

print("\nALL EDGE-CASE DEBUG VERIFICATION TESTS PASSED!")
