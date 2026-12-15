"""Symmetric encryption for secrets stored in the database (e.g. the Claude API key)."""

import base64
import hashlib
import os
from functools import lru_cache
from pathlib import Path

from cryptography.fernet import Fernet, InvalidToken

from skillsgen.core.config import get_settings


def _key_material() -> bytes:
    s = get_settings()
    if s.secret_key:
        return s.secret_key.encode()
    path = Path(s.data_dir) / "secret.key"
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "wb") as f:
            f.write(base64.urlsafe_b64encode(os.urandom(32)))
    return path.read_bytes().strip()


@lru_cache
def _fernet() -> Fernet:
    return Fernet(base64.urlsafe_b64encode(hashlib.sha256(_key_material()).digest()))


def encrypt(value: str) -> str:
    return _fernet().encrypt(value.encode()).decode()


def decrypt(token: str) -> str | None:
    """None when the secret key changed since encryption: the value must be entered again."""
    try:
        return _fernet().decrypt(token.encode()).decode()
    except InvalidToken:
        return None


def signing_key() -> bytes:
    """Key for signing session cookies, derived from the same secret (different purpose, different key)."""
    return hashlib.sha256(b"session:" + _key_material()).digest()
