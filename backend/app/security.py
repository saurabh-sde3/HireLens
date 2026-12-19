"""Password hashing and signed tokens (login, email verification, password reset)."""
import hashlib
from datetime import datetime, timedelta, timezone

import bcrypt
import jwt

from app.config import get_settings

ALGO = "HS256"


def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode()[:72], bcrypt.gensalt()).decode()


def verify_password(password: str, hashed: str) -> bool:
    try:
        return bcrypt.checkpw(password.encode()[:72], hashed.encode())
    except ValueError:
        return False


def _fingerprint(password_hash: str) -> str:
    # Changes whenever the password changes, so reset links stop working after use.
    return hashlib.sha256(password_hash.encode()).hexdigest()[:16]


def make_token(user_id: str, purpose: str, minutes: int, password_hash: str = "") -> str:
    s = get_settings()
    now = datetime.now(timezone.utc)
    payload = {"sub": str(user_id), "purpose": purpose, "iat": now, "exp": now + timedelta(minutes=minutes)}
    if purpose == "reset":
        payload["fp"] = _fingerprint(password_hash)
    return jwt.encode(payload, s.secret_key, algorithm=ALGO)


def read_token(token: str, purpose: str) -> dict | None:
    try:
        data = jwt.decode(token, get_settings().secret_key, algorithms=[ALGO])
    except jwt.PyJWTError:
        return None
    if data.get("purpose") != purpose:
        return None
    return data


def access_token(user_id: str) -> str:
    return make_token(user_id, "access", get_settings().access_token_minutes)


def reset_token_valid(data: dict, password_hash: str) -> bool:
    return data.get("fp") == _fingerprint(password_hash)
