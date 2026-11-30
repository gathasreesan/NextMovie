import base64
import hashlib
import hmac
import json
import os
import secrets
import time
from pathlib import Path
from dotenv import load_dotenv
from supabase import create_client

ROOT_DIR = Path(__file__).resolve().parent.parent
load_dotenv(ROOT_DIR / ".env")

DATA_DIR = ROOT_DIR / "data"
CREDENTIALS_FILE = DATA_DIR / "auth_credentials.json"

TOKEN_TTL_SECONDS = 30 * 24 * 3600  # 30 days
_DEV_FALLBACK_SECRET = secrets.token_hex(32) if os.environ.get("ENV") == "production" else "nextmovie-local-dev-secret-change-in-prod"
_DB_AUTH_SUPPORTED: bool | None = None

_supabase = None


def _get_supabase():
    global _supabase
    if _supabase is None:
        url = os.environ.get("SUPABASE_URL")
        key = os.environ.get("SUPABASE_SERVICE_KEY")
        if url and key:
            _supabase = create_client(url, key)
    return _supabase


def _db_supports_password_columns() -> bool:
    """Check once whether Supabase `users` table has `password_hash` and `password_salt` columns."""
    global _DB_AUTH_SUPPORTED
    if _DB_AUTH_SUPPORTED is not None:
        return _DB_AUTH_SUPPORTED
    sb = _get_supabase()
    if sb is None:
        _DB_AUTH_SUPPORTED = False
        return False
    try:
        sb.table("users").select("id, password_hash, password_salt").limit(1).execute()
        _DB_AUTH_SUPPORTED = True
    except Exception:
        _DB_AUTH_SUPPORTED = False
    return _DB_AUTH_SUPPORTED


def _get_session_secret() -> bytes:
    secret = os.environ.get("SESSION_SECRET") or _DEV_FALLBACK_SECRET
    return secret.encode("utf-8")


def _b64url_encode(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _b64url_decode(text: str) -> bytes:
    pad = "=" * ((4 - len(text) % 4) % 4)
    return base64.urlsafe_b64decode(text + pad)


def create_session_token(user_id: str, username: str) -> str:
    """Issue a signed HMAC-SHA256 stateless session token."""
    payload = {
        "sub": user_id,
        "username": username,
        "iat": int(time.time()),
        "exp": int(time.time()) + TOKEN_TTL_SECONDS,
    }
    payload_b64 = _b64url_encode(json.dumps(payload, separators=(",", ":")).encode("utf-8"))
    sig = hmac.new(_get_session_secret(), payload_b64.encode("ascii"), hashlib.sha256).digest()
    return f"{payload_b64}.{_b64url_encode(sig)}"


def verify_session_token(token: str) -> dict | None:
    """Verify signature and expiration of a session token; returns payload dict or None."""
    try:
        if not token or "." not in token:
            return None
        payload_b64, sig_b64 = token.split(".", 1)
        expected_sig = hmac.new(_get_session_secret(), payload_b64.encode("ascii"), hashlib.sha256).digest()
        provided_sig = _b64url_decode(sig_b64)
        if not hmac.compare_digest(expected_sig, provided_sig):
            return None
        payload = json.loads(_b64url_decode(payload_b64).decode("utf-8"))
        if int(payload.get("exp", 0)) < int(time.time()):
            return None
        return payload
    except Exception:
        return None


def _ensure_dir():
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    if not CREDENTIALS_FILE.exists():
        with open(CREDENTIALS_FILE, "w", encoding="utf-8") as f:
            json.dump({}, f)


def _load_credentials() -> dict:
    _ensure_dir()
    try:
        with open(CREDENTIALS_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}


def _save_credentials(data: dict):
    _ensure_dir()
    with open(CREDENTIALS_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2)


def hash_password(password: str, salt: str | None = None) -> tuple[str, str]:
    if not salt:
        salt = secrets.token_hex(16)
    hashed = hashlib.pbkdf2_hmac(
        "sha256",
        password.encode("utf-8"),
        salt.encode("utf-8"),
        100000,
    ).hex()
    return hashed, salt


def save_user_credentials(user_id: str, username: str, password: str):
    clean_username = username.strip().lower()
    hashed, salt = hash_password(password)

    # Primary persistent store: Supabase `users` table if password columns exist
    if _db_supports_password_columns():
        try:
            sb = _get_supabase()
            sb.table("users").update({
                "password_hash": hashed,
                "password_salt": salt,
            }).eq("id", user_id).execute()
            return
        except Exception as e:
            print(f"Supabase password save warning: {e}")

    # Local fallback store (for dev before DB schema migration)
    creds = _load_credentials()
    creds[clean_username] = {
        "user_id": user_id,
        "username": clean_username,
        "password_hash": hashed,
        "salt": salt,
    }
    _save_credentials(creds)


def verify_user_credentials(username: str, password: str) -> bool:
    clean_username = username.strip().lower()

    if _db_supports_password_columns():
        try:
            sb = _get_supabase()
            resp = (
                sb.table("users")
                .select("password_hash, password_salt")
                .eq("username", clean_username)
                .limit(1)
                .execute()
            )
            if resp.data and resp.data[0].get("password_hash") and resp.data[0].get("password_salt"):
                row = resp.data[0]
                hashed, _ = hash_password(password, row["password_salt"])
                return secrets.compare_digest(hashed, row["password_hash"])
        except Exception as e:
            print(f"Supabase password verify warning: {e}")

    creds = _load_credentials()
    record = creds.get(clean_username)
    if not record:
        return False
    hashed, _ = hash_password(password, record["salt"])
    return secrets.compare_digest(hashed, record["password_hash"])


def user_has_password(username: str) -> bool:
    clean_username = username.strip().lower()
    if _db_supports_password_columns():
        try:
            sb = _get_supabase()
            resp = (
                sb.table("users")
                .select("password_hash")
                .eq("username", clean_username)
                .limit(1)
                .execute()
            )
            if resp.data and resp.data[0].get("password_hash"):
                return True
        except Exception:
            pass
    creds = _load_credentials()
    return clean_username in creds


def set_user_password(user_id: str, username: str, password: str):
    save_user_credentials(user_id, username, password)


def get_auth_storage_mode() -> str:
    if _DB_AUTH_SUPPORTED is True:
        return "supabase"
    if _DB_AUTH_SUPPORTED is False:
        return "local_json_fallback"
    return "lazy_init"
