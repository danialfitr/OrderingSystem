"""SHA-256 staff authentication and role validation."""

import hashlib
import hmac

from .db import fetch_one

ALLOWED_ROLES = ("cashier", "manager", "kitchen")


def hash_password(password):
    """Hash a password as lowercase SHA-256 hex (matching the supplied schema)."""
    if not isinstance(password, str):
        raise ValueError("Password must be text.")
    return hashlib.sha256(password.encode("utf-8")).hexdigest()


def verify_password(password, stored_hash):
    """Compare a submitted password with its stored SHA-256 hash."""
    if not isinstance(password, str) or not isinstance(stored_hash, str):
        return False
    return hmac.compare_digest(hash_password(password), stored_hash.lower())


def authenticate(username, password):
    """Return a public staff record for valid credentials, otherwise None."""
    if not isinstance(username, str) or not username.strip():
        return None
    if not isinstance(password, str) or not password:
        return None

    user = fetch_one(
        "SELECT user_id, username, password_hash, role FROM users WHERE username = %s",
        (username.strip(),),
    )
    if user is None or user["role"] not in ALLOWED_ROLES:
        return None
    if not verify_password(password, user["password_hash"]):
        return None
    return {"user_id": user["user_id"], "username": user["username"], "role": user["role"]}


def require_role(user, required_roles):
    """Raise PermissionError unless user has one of the specified roles."""
    if not isinstance(user, dict) or user.get("role") not in required_roles:
        raise PermissionError("Please sign in with an authorized staff account.")
    return user
