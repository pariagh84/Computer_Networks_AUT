"""Salted password hashing; no credential logging."""
import hashlib
import hmac
import secrets

# Fixed per stored account; ~600k SHA-256 iterations is intentionally costly.
# Tests use the same production setting rather than reducing password cost.
ITERATIONS = 600_000


def hash_password(password: str) -> tuple[bytes, bytes, int]:
    """Return (salt, derived key, iteration count)."""
    salt = secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac('sha256', password.encode('utf-8'), salt,
                               ITERATIONS)
    return salt, digest, ITERATIONS


def verify_password(password: str, salt: bytes, digest: bytes,
                    iterations: int) -> bool:
    candidate = hashlib.pbkdf2_hmac('sha256', password.encode('utf-8'), salt,
                                  iterations)
    return hmac.compare_digest(candidate, digest)
