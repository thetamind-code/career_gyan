"""Encrypt connector tokens at rest. Key is derived from SECRET_KEY, so rotating SECRET_KEY means re-entering tokens."""
import base64
import hashlib

from cryptography.fernet import Fernet, InvalidToken

from ..config import settings


def _fernet() -> Fernet:
    key = hashlib.sha256(("instaveda-connector-secrets:" + settings.secret_key).encode()).digest()
    return Fernet(base64.urlsafe_b64encode(key))


def encrypt(value: str) -> str:
    return _fernet().encrypt(value.encode()).decode()


def decrypt(token: str | None) -> str | None:
    if not token:
        return None
    try:
        return _fernet().decrypt(token.encode()).decode()
    except InvalidToken:
        return None  # SECRET_KEY changed: treat as not configured so the UI asks for the token again


def hint(value: str) -> str:
    return "••••" + value[-4:] if len(value) >= 8 else "••••"
