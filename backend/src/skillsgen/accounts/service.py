"""Accounts of the web app: local users with roles, passwords and signed session cookies.

Company login (OIDC) arrives in a later step and fills `oidc_subject` on the same table.
"""

import base64
import hashlib
import hmac
import os
import re
import time
from datetime import UTC, datetime
from uuid import UUID

from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from skillsgen.core.secrets import signing_key
from skillsgen.domain.models import AppUser, Role

USERNAME_RE = re.compile(r"^[a-z0-9][a-z0-9._@-]{1,127}$")
MIN_PASSWORD = 10


class AccountError(ValueError):
    """A request the user can fix (message in the interface language of the app: Italian)."""


class CurrentUser(BaseModel):
    id: UUID | None = None
    username: str
    display_name: str
    roles: list[Role] = Field(default_factory=list)

    def has(self, role: Role) -> bool:
        return role in self.roles

    @property
    def signature(self) -> str:
        """How the user signs changesets and versions."""
        return self.display_name or self.username


class UserIn(BaseModel):
    username: str
    display_name: str
    email: str = ""
    password: str
    roles: list[Role] = Field(default_factory=list)


class UserPatch(BaseModel):
    display_name: str | None = None
    email: str | None = None
    roles: list[Role] | None = None
    active: bool | None = None
    password: str | None = None


class UserOut(BaseModel):
    id: UUID
    username: str
    display_name: str
    email: str
    roles: list[Role]
    active: bool
    last_login_at: datetime | None


def _out(u: AppUser) -> UserOut:
    return UserOut(
        id=u.id,
        username=u.username,
        display_name=u.display_name,
        email=u.email,
        roles=[Role(r) for r in u.roles],
        active=u.active,
        last_login_at=u.last_login_at,
    )


# ---------------------------------------------------------------- passwords


def hash_password(password: str) -> str:
    salt = os.urandom(16)
    digest = hashlib.scrypt(password.encode(), salt=salt, n=2**14, r=8, p=1, dklen=32)
    return "scrypt$16384$8$1$" + base64.b64encode(salt).decode() + "$" + base64.b64encode(digest).decode()


def verify_password(password: str, stored: str | None) -> bool:
    if not stored or not stored.startswith("scrypt$"):
        return False
    _, n, r, p, salt, digest = stored.split("$")
    expected = base64.b64decode(digest)
    actual = hashlib.scrypt(
        password.encode(), salt=base64.b64decode(salt), n=int(n), r=int(r), p=int(p), dklen=len(expected)
    )
    return hmac.compare_digest(actual, expected)


def _check_password(password: str) -> None:
    if len(password) < MIN_PASSWORD:
        raise AccountError(f"La password deve avere almeno {MIN_PASSWORD} caratteri")


# ---------------------------------------------------------------- sessions


def issue_session(user_id: UUID, tenant_id: UUID, hours: int) -> str:
    expires = int(time.time()) + hours * 3600
    payload = f"{user_id}.{tenant_id}.{expires}"
    sig = hmac.new(signing_key(), payload.encode(), hashlib.sha256).hexdigest()
    return f"{payload}.{sig}"


def read_session(token: str | None) -> tuple[UUID, UUID] | None:
    """(user id, tenant id) of a valid, unexpired cookie; None otherwise."""
    if not token or token.count(".") != 3:
        return None
    user, tenant, expires, sig = token.split(".")
    expected = hmac.new(signing_key(), f"{user}.{tenant}.{expires}".encode(), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(sig, expected) or not expires.isdigit() or int(expires) < time.time():
        return None
    try:
        return UUID(user), UUID(tenant)
    except ValueError:
        return None


class LoginThrottle:
    """Five wrong passwords for a user name lock it for a minute (per server process)."""

    def __init__(self, limit: int = 5, seconds: int = 60) -> None:
        self.limit, self.seconds = limit, seconds
        self.failures: dict[str, list[float]] = {}

    def blocked(self, username: str) -> bool:
        now = time.time()
        recent = [t for t in self.failures.get(username, []) if now - t < self.seconds]
        self.failures[username] = recent
        return len(recent) >= self.limit

    def failed(self, username: str) -> None:
        self.failures.setdefault(username, []).append(time.time())

    def succeeded(self, username: str) -> None:
        self.failures.pop(username, None)


# ---------------------------------------------------------------- users


def setup_required(session: Session) -> bool:
    """True until the first user exists: the first visitor creates the administrator."""
    return not session.scalar(select(func.count()).select_from(AppUser))


def _clean_username(username: str) -> str:
    name = username.strip().lower()
    if not USERNAME_RE.match(name):
        raise AccountError("Nome utente non valido: lettere minuscole, numeri e . _ @ - (almeno 2 caratteri)")
    return name


def create_user(session: Session, tenant_id: UUID, data: UserIn) -> UserOut:
    username = _clean_username(data.username)
    if session.scalar(select(AppUser).where(AppUser.username == username)):
        raise AccountError(f"Esiste già un utente {username}")
    _check_password(data.password)
    user = AppUser(
        tenant_id=tenant_id,
        username=username,
        display_name=data.display_name.strip() or username,
        email=data.email.strip(),
        password_hash=hash_password(data.password),
        roles=sorted({r.value for r in data.roles}),
    )
    session.add(user)
    session.flush()
    return _out(user)


def list_users(session: Session) -> list[UserOut]:
    return [_out(u) for u in session.scalars(select(AppUser).order_by(AppUser.username))]


def _admins(session: Session) -> int:
    return sum(
        1 for u in session.scalars(select(AppUser).where(AppUser.active.is_(True))) if Role.ADMIN in u.roles
    )


def update_user(session: Session, user_id: UUID, patch: UserPatch, by: CurrentUser) -> UserOut:
    user = session.get(AppUser, user_id)
    if user is None:
        raise AccountError("Utente non trovato")
    if patch.active is False and user.id == by.id:
        raise AccountError("Non puoi disattivare il tuo utente")
    losing_admin = Role.ADMIN in user.roles and (
        (patch.roles is not None and Role.ADMIN not in patch.roles) or patch.active is False
    )
    if losing_admin and user.active and _admins(session) <= 1:
        raise AccountError("Serve almeno un amministratore attivo")
    if patch.display_name is not None:
        user.display_name = patch.display_name.strip() or user.username
    if patch.email is not None:
        user.email = patch.email.strip()
    if patch.roles is not None:
        user.roles = sorted({r.value for r in patch.roles})
    if patch.active is not None:
        user.active = patch.active
    if patch.password:
        _check_password(patch.password)
        user.password_hash = hash_password(patch.password)
    session.flush()
    return _out(user)


def authenticate(session: Session, username: str, password: str) -> AppUser | None:
    user = session.scalar(select(AppUser).where(AppUser.username == username.strip().lower()))
    if user is None or not user.active or not verify_password(password, user.password_hash):
        return None
    user.last_login_at = datetime.now(UTC)
    return user
