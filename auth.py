import secrets
import hashlib
from datetime import datetime, UTC, timedelta

def hash_password(password: str) -> str:
    """Hash a password using PBKDF2 with SHA256."""
    salt = secrets.token_hex(32)
    iterations = 100000
    key = hashlib.pbkdf2_hmac('sha256', password.encode(), salt.encode(), iterations)
    return f"pbkdf2_sha256$100000${salt}${key.hex()}"

def verify_password(password: str, hashed: str) -> bool:
    """Verify a password against its hash."""
    try:
        algo, iterations, salt, key = hashed.split('$')
        iterations = int(iterations)
        test_key = hashlib.pbkdf2_hmac('sha256', password.encode(), salt.encode(), iterations)
        return test_key.hex() == key
    except (ValueError, IndexError):
        return False

def generate_verification_token() -> str:
    """Generate a secure verification token."""
    return secrets.token_urlsafe(32)

def get_token_expiry() -> str:
    """Return ISO format timestamp for token expiry (24 hours from now)."""
    return (datetime.now(UTC) + timedelta(hours=24)).isoformat()

def is_token_expired(expires_at: str) -> bool:
    """Check if token has expired."""
    try:
        expiry = datetime.fromisoformat(expires_at)
        return datetime.now(UTC) > expiry
    except (ValueError, TypeError):
        return True
