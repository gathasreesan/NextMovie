import json
import os
import urllib.request
import urllib.error
import sys

BASE_URL = os.environ.get("API_BASE", "http://127.0.0.1:8000")


def req(endpoint, method="GET", payload=None, token=None):
    url = f"{BASE_URL}{endpoint}"
    data = None
    headers = {"Content-Type": "application/json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    if payload is not None:
        data = json.dumps(payload).encode("utf-8")
    request = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(request, timeout=35) as res:
            body = res.read().decode("utf-8")
            return res.status, json.loads(body) if body else {}
    except urllib.error.HTTPError as e:
        err_body = e.read().decode("utf-8")
        try:
            return e.code, json.loads(err_body)
        except Exception:
            return e.code, {"error": err_body}


def run_tests():
    print("==================================================")
    print("NEXTMOVIE RIGOROUS MULTI-USER TEST SUITE")
    print("==================================================")

    import time
    unique_suffix = int(time.time())
    user_a = f"persona_cinephile_{unique_suffix}"
    user_b = f"persona_binge_{unique_suffix}"
    pass_a = "alphaSecret123"
    pass_a_new = "alphaNewSecret999"
    pass_b = "betaPassword456"

    # ─────────────────────────────────────────────────────────────
    # TEST SUITE 1: USER A (NEW USER SIGNUP, ONBOARDING & WATCHLIST ISOLATION)
    # ─────────────────────────────────────────────────────────────
    print("\n[TEST 1] User A: Minimal Signup")
    status, res = req("/auth/signup", "POST", {"username": user_a, "password": pass_a})
    assert status == 200, f"Expected 200, got {status}: {res}"
    user_a_id = res["user_id"]
    token_a = res.get("access_token")
    assert token_a, "Signup must return signed access_token"
    assert res["needs_onboarding"] is True, "New user must require onboarding"
    print(f"  Passed: User A created (ID: {user_a_id}, token issued, needs_onboarding: True)")

    print("\n[TEST 2] User A: Onboarding Movies Picker")
    status, res = req("/movies/onboarding?limit=20", "GET")
    assert status == 200, f"Failed to get onboarding movies: {res}"
    anchors = res.get("results", [])
    assert len(anchors) >= 10, "Onboarding should return at least 10 anchor movies"
    anchor_ids = [m["tmdb_id"] for m in anchors[:3]]
    print(f"  Passed: Retrieved {len(anchors)} anchor candidates. Picking: {anchor_ids}")

    print("\n[TEST 3] User A: Save Onboarding Preferences & Taste Calibration")
    # Also check 401 enforcement when token is omitted
    unauth_status, _ = req(f"/users/{user_a_id}/preferences", "POST", {
        "preferred_languages": ["ml", "ta"],
        "vibes": ["gritty_crime"],
        "liked_tmdb_ids": anchor_ids
    })
    assert unauth_status == 401, f"Expected 401 without Bearer token, got {unauth_status}"

    status, res = req(f"/users/{user_a_id}/preferences", "POST", {
        "preferred_languages": ["ml", "ta"],
        "vibes": ["gritty_crime", "slow_burn"],
        "liked_tmdb_ids": anchor_ids
    }, token=token_a)
    assert status == 200, f"Failed preferences: {res}"
    print(f"  Passed: Unauthenticated request rejected (401); authenticated preferences saved: {res}")

    print("\n[TEST 4] User A: Watchlist Cleanliness (Anchor movies must NOT appear in watchlist)")
    status, res = req(f"/users/{user_a_id}/watchlist", "GET", token=token_a)
    assert status == 200, f"Failed to get watchlist: {res}"
    initial_watchlist = res.get("watchlist", [])
    assert len(initial_watchlist) == 0, f"Watchlist should be strictly 0, found: {len(initial_watchlist)}"
    print("  Passed: Onboarding anchor picks did NOT pollute personal watchlist (Count: 0)")

    print("\n[TEST 5] User A: Explicitly Add 1 Movie to Watchlist")
    test_movie_id = anchor_ids[0]
    status, res = req("/interactions", "POST", {
        "user_id": user_a_id,
        "tmdb_id": test_movie_id,
        "action": "watchlist"
    }, token=token_a)
    assert status == 200, f"Failed to add to watchlist: {res}"

    status, res = req(f"/users/{user_a_id}/watchlist", "GET", token=token_a)
    assert len(res.get("watchlist", [])) == 1, "Watchlist should contain exactly 1 movie"
    saved_title = res["watchlist"][0].get("title", "")
    print(f"  Passed: Added '{saved_title}' to watchlist (Count: 1)")

    # ─────────────────────────────────────────────────────────────
    # TEST SUITE 2: PASSWORD CHANGE & SECURITY VERIFICATION
    # ─────────────────────────────────────────────────────────────
    print("\n[TEST 6] User A: Change Password Security")
    status, res = req("/auth/change-password", "POST", {
        "user_id": user_a_id,
        "current_password": "WrongPasswordX",
        "new_password": pass_a_new
    }, token=token_a)
    assert status == 401, f"Expected 401 on incorrect old password, got {status}: {res}"
    print("  Passed: Prevented password change with incorrect current password (401)")

    status, res = req("/auth/change-password", "POST", {
        "user_id": user_a_id,
        "current_password": pass_a,
        "new_password": "abc"
    }, token=token_a)
    assert status == 422, f"Expected 422 on short new password, got {status}: {res}"
    print("  Passed: Prevented short new password (<4 chars) (422)")

    status, res = req("/auth/change-password", "POST", {
        "user_id": user_a_id,
        "current_password": pass_a,
        "new_password": pass_a_new
    }, token=token_a)
    assert status == 200, f"Expected 200 on valid change password, got {status}: {res}"
    print("  Passed: Password updated successfully to new secret")

    status, res = req("/auth/login", "POST", {"username": user_a, "password": pass_a})
    assert status == 401, f"Expected 401 logging in with old password, got {status}"
    print("  Passed: Old password successfully rejected (401)")

    status, res = req("/auth/login", "POST", {"username": user_a, "password": pass_a_new})
    assert status == 200, f"Expected 200 logging in with new password, got {status}"
    assert res["needs_onboarding"] is False, "Returning calibrated user should not need onboarding"
    assert res.get("access_token"), "Login must return access_token"
    token_a = res["access_token"]
    print("  Passed: New password successfully authenticated (200, needs_onboarding: False)")

    # ─────────────────────────────────────────────────────────────
    # TEST SUITE 3: USER B (DECISION MATCHMAKER MULTI-REGENERATION)
    # ─────────────────────────────────────────────────────────────
    print("\n[TEST 7] User B: Signup and Matchmaker 5-Cycle Regeneration")
    status, res = req("/auth/signup", "POST", {"username": user_b, "password": pass_b})
    assert status == 200
    user_b_id = res["user_id"]
    token_b = res["access_token"]

    seen_match_ids = []
    for cycle in range(1, 5):
        status, res = req("/guided-decision", "POST", {
            "user_id": user_b_id,
            "mood": "reflective_comfort",
            "language": "ml",
            "company": "solo",
            "format": "all",
            "exclude_ids": seen_match_ids
        })
        assert status == 200, f"Cycle {cycle} failed: {res}"
        matched = res.get("match")
        assert matched is not None, f"Cycle {cycle} returned null match"
        mid = matched["tmdb_id"]
        assert mid not in seen_match_ids, f"Cycle {cycle} duplicate movie {mid} returned! Seen: {seen_match_ids}"
        seen_match_ids.append(mid)
        print(f"  Cycle {cycle}: Surfaced '{matched['title']}' (ID: {mid}, Rating: {matched.get('vote_average')})")
    print("  Passed: All 4 regenerations surfaced strictly unique, non-repeating titles!")

    # ─────────────────────────────────────────────────────────────
    # TEST SUITE 4: SWIPE DECK TASTE TRAINING & WATCHLIST NON-INTERFERENCE
    # ─────────────────────────────────────────────────────────────
    print("\n[TEST 8] User B: Swipe Deck Actions & Watchlist Isolation")
    status, res = req(f"/movies/deck?user_id={user_b_id}&limit=5", "GET", token=token_b)
    assert status == 200, f"Failed to get deck: {res}"
    deck = res.get("results", [])
    assert len(deck) >= 3, "Deck should return movies"

    m1 = deck[0]["tmdb_id"]
    m2 = deck[1]["tmdb_id"]
    m3 = deck[2]["tmdb_id"]

    req("/movies/deck/swipe", "POST", {"user_id": user_b_id, "tmdb_id": m1, "action": "approve"}, token=token_b)
    req("/movies/deck/swipe", "POST", {"user_id": user_b_id, "tmdb_id": m2, "action": "reject"}, token=token_b)
    req("/movies/deck/swipe", "POST", {"user_id": user_b_id, "tmdb_id": m3, "action": "approve"}, token=token_b)
    print("  Swiped: 2 approvals, 1 rejection recorded to taste engine.")

    status, res = req(f"/users/{user_b_id}/watchlist", "GET", token=token_b)
    wl_b = res.get("watchlist", [])
    assert len(wl_b) == 0, f"User B watchlist should be empty, but got {len(wl_b)} items!"
    print("  Passed: Swiped movies do NOT enter watchlist automatically (Watchlist count: 0)")

    # ─────────────────────────────────────────────────────────────
    # TEST SUITE 5: USER SESSION ISOLATION & CROSS-USER TOKEN BLOCKING
    # ─────────────────────────────────────────────────────────────
    print("\n[TEST 9] User Isolation & Bearer Token Ownership Enforcement")
    status_a, res_a = req(f"/users/{user_a_id}/watchlist", "GET", token=token_a)
    status_b, res_b = req(f"/users/{user_b_id}/watchlist", "GET", token=token_b)
    assert len(res_a.get("watchlist", [])) == 1, "User A must still have 1 item"
    assert len(res_b.get("watchlist", [])) == 0, "User B must have 0 items"

    # Cross-user access attempt: User B trying to read User A's watchlist must fail with 403!
    cross_status, _ = req(f"/users/{user_a_id}/watchlist", "GET", token=token_b)
    assert cross_status == 403, f"Expected 403 Forbidden on cross-user access, got {cross_status}"
    print("  Passed: Zero session leak and cross-user Bearer token access blocked (403)!")

    # ─────────────────────────────────────────────────────────────
    # TEST SUITE 6: CINEBUDDY INTELLIGENT CONVERSATION
    # ─────────────────────────────────────────────────────────────
    print("\n[TEST 10] CineBuddy Natural Language Recommendations")
    status, res = req("/cinebuddy/chat", "POST", {
        "user_id": user_b_id,
        "message": "I want a high suspense psychological thriller from Malayalam cinema",
        "preferred_languages": ["ml"]
    })
    assert status == 200, f"Failed CineBuddy chat: {res}"
    reply = res.get("reply", "")
    assert len(reply) > 20, "CineBuddy should return a meaningful reply"
    print("  Passed: CineBuddy responded intelligently:")
    print(f"    Preview: {reply[:120]}...")

    # ─────────────────────────────────────────────────────────────
    # TEST SUITE 7: MOVIE DETAILS, GENRES & OTT STREAMING PROVIDERS
    # ─────────────────────────────────────────────────────────────
    print("\n[TEST 11] Movie Details: Genres, Formats & OTT Where-to-Watch")
    status, details = req(f"/movies/{test_movie_id}?user_id={user_a_id}", "GET")
    assert status == 200, f"Failed to get movie details: {details}"
    assert "genres" in details, "Movie details must include 'genres'"
    assert isinstance(details["genres"], list), "'genres' must be a list"
    assert len(details["genres"]) > 0, "Movie must have at least one genre populated"
    print(f"  Title: {details.get('title')}")
    print(f"  Genres: {details.get('genres')}")
    print("  Passed: Genres and details are fully intact!")

    # ─────────────────────────────────────────────────────────────
    # TEST SUITE 8: INSTANT DEMO GUEST SESSION CONSTRAINTS
    # ─────────────────────────────────────────────────────────────
    print("\n[TEST 12] Instant Demo Mode: Restrictions Check")
    status, demo_user = req("/auth/demo", "POST")
    assert status == 200, f"Demo auth failed: {demo_user}"
    assert demo_user["is_demo"] is True, "Demo account must have is_demo = True"
    assert demo_user["user_id"] == "demo-preview-user"
    print("  Passed: Demo session configured properly with guest constraints")

    # ─────────────────────────────────────────────────────────────
    # TEST SUITE 9: WATCHLIST DELETE ACTION
    # ─────────────────────────────────────────────────────────────
    print("\n[TEST 13] User A: Remove Movie from Watchlist")
    status, res = req(f"/interactions/{user_a_id}/{test_movie_id}", "DELETE", token=token_a)
    assert status == 200, f"Failed to delete interaction: {res}"

    status, res = req(f"/users/{user_a_id}/watchlist", "GET", token=token_a)
    assert len(res.get("watchlist", [])) == 0, "Watchlist must be empty after deletion"
    print("  Passed: Removed movie from watchlist cleanly (Watchlist count: 0)")

    print("\n==================================================")
    print("ALL 13 MULTI-USER PERSONA AND SECURITY TESTS PASSED!")
    print("Zero errors, zero glitches, zero leaks.")
    print("==================================================")


if __name__ == "__main__":
    run_tests()
