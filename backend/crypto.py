from cryptography.fernet import Fernet

from backend.config import settings


def _get_fernet(key: str | bytes | None = None) -> Fernet:
    raw_key = key if key is not None else settings.FERNET_KEY
    if not raw_key:
        raise ValueError("FERNET_KEY is not configured")
    if isinstance(raw_key, str):
        raw_key = raw_key.encode("utf-8")
    return Fernet(raw_key)


def encrypt_bytes(data: bytes, key: str | bytes | None = None) -> bytes:
    """Encrypt raw bytes using Fernet."""
    return _get_fernet(key).encrypt(data)


def decrypt_bytes(token: bytes, key: str | bytes | None = None) -> bytes:
    """Decrypt Fernet-encrypted bytes."""
    return _get_fernet(key).decrypt(token)
