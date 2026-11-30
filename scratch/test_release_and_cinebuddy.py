import json
import os
import requests

API_BASE = os.environ.get("API_BASE", "http://127.0.0.1:8000")

print("--- 1. Testing Movie Details & Release Status ---")
# The Matrix (tmdb_id: 603)
r = requests.get(f"{API_BASE}/movies/details/603", timeout=10)
assert r.status_code == 200, f"Failed: {r.status_code}"
d = r.json()
print(f"Title: {d.get('title')}")
print(f"Release Date: {d.get('release_date')}")
print(f"Formatted Release Date: {d.get('formatted_release_date')}")
print(f"Is Released: {d.get('is_released')}")
print(f"Release Badge: {d.get('release_badge')}")
print(f"Release Detail: {d.get('release_detail')}")
assert d.get("is_released") is True
assert d.get("release_badge") == "Released"

print("\n--- 2. Testing CineBuddy Chat Turn 1: Initial Prompt ---")
chat_payload_1 = {
    "message": "recommend gripping suspense thrillers with plot twists",
    "history": [],
    "preferred_languages": ["en"],
    "seen_ids": []
}
r1 = requests.post(f"{API_BASE}/chat", json=chat_payload_1, timeout=15)
assert r1.status_code == 200, f"Turn 1 failed: {r1.status_code}"
res1 = r1.json()
movies1 = res1.get("movies", [])
ids1 = [m["tmdb_id"] for m in movies1]
print(f"Turn 1 returned {len(movies1)} movies:")
for m in movies1:
    print(f"  - {m.get('title')} ({m.get('release_badge')} · {m.get('release_detail')}) [ID: {m.get('tmdb_id')}]")
print(f"Turn 1 reply snippet:\n{res1.get('reply')[:280]}...")

print("\n--- 3. Testing CineBuddy Chat Turn 2: Follow-Up 'give me another one' ---")
# Pass the history and seen_ids
chat_history = [
    {"role": "user", "content": chat_payload_1["message"]},
    {"role": "assistant", "content": res1.get("reply")}
]
chat_payload_2 = {
    "message": "give me another one",
    "history": chat_history,
    "preferred_languages": ["en"],
    "seen_ids": ids1
}
r2 = requests.post(f"{API_BASE}/chat", json=chat_payload_2, timeout=15)
assert r2.status_code == 200, f"Turn 2 failed: {r2.status_code}"
res2 = r2.json()
movies2 = res2.get("movies", [])
ids2 = [m["tmdb_id"] for m in movies2]
print(f"Turn 2 returned {len(movies2)} movies:")
for m in movies2:
    print(f"  - {m.get('title')} ({m.get('release_badge')} · {m.get('release_detail')}) [ID: {m.get('tmdb_id')}]")

# Verify STRICT zero overlap
intersection = set(ids1).intersection(set(ids2))
print(f"Overlap between Turn 1 and Turn 2: {intersection}")
assert len(intersection) == 0, f"Duplication detected! Overlap: {intersection}"
print("VERIFICATION PASSED: Absolutely ZERO repeated suggestions across turns!")

print("\n--- 4. Testing CineBuddy Chat Turn 3: Curated Anime Request ---")
chat_payload_3 = {
    "message": "recommend best popular anime series to watch",
    "history": chat_history,
    "preferred_languages": ["ja", "en"],
    "seen_ids": ids1 + ids2
}
r3 = requests.post(f"{API_BASE}/chat", json=chat_payload_3, timeout=15)
assert r3.status_code == 200, f"Turn 3 failed: {r3.status_code}"
res3 = r3.json()
movies3 = res3.get("movies", [])
print(f"Turn 3 returned {len(movies3)} anime titles:")
for m in movies3:
    print(f"  - {m.get('title')} ({m.get('release_badge')} · {m.get('release_detail')}) [Genres: {m.get('genres')}]")

assert len(movies3) > 0, "No anime found!"
print("VERIFICATION PASSED: Curated anime request succeeded!")

print("\nALL VERIFICATIONS PASSED SUCCESSFULLY!")
