"""Request dependencies: tenant, database session, methodology and the signed-in user.

With `auth_mode = local` (default) the user comes from the session cookie and must be active; with
`auth_mode = off` (tests, quick demos) the user name comes from the X-User header and has every role."""

from collections.abc import Callable, Iterator
from contextlib import AbstractContextManager
from typing import Annotated
from uuid import UUID

from fastapi import Depends, Header, HTTPException, Request
from sqlalchemy.orm import Session

from skillsgen.accounts import CurrentUser, read_session
from skillsgen.core.config import get_settings
from skillsgen.domain.models import AppUser, Role
from skillsgen.methodology import Methodology, default_methodology

SessionFactory = Callable[[], AbstractContextManager[Session]]


def get_tenant_id() -> UUID:
    return UUID(get_settings().default_tenant_id)


def get_session_factory() -> SessionFactory:
    from skillsgen.core.db import tenant_session

    tenant = get_tenant_id()
    return lambda: tenant_session(tenant)


def get_session(factory: Annotated[SessionFactory, Depends(get_session_factory)]) -> Iterator[Session]:
    with factory() as session:
        yield session


def get_methodology() -> Methodology:
    return default_methodology()


SESSION_COOKIE = "sg_session"
ROLE_NAMES = {Role.AI_ENGINEER: "AI Engineer", Role.AI_APPROVER: "AI Approver", Role.ADMIN: "Amministratore"}


def optional_user(
    request: Request,
    factory: Annotated[SessionFactory, Depends(get_session_factory)],
    tenant: Annotated[UUID, Depends(get_tenant_id)],
    x_user: Annotated[str | None, Header()] = None,
) -> CurrentUser | None:
    if get_settings().auth_mode == "off":
        name = x_user or "utente"
        return CurrentUser(username=name, display_name=name, roles=list(Role))
    found = read_session(request.cookies.get(SESSION_COOKIE))
    if found is None or found[1] != tenant:
        return None
    with factory() as session:
        user = session.get(AppUser, found[0])
        if user is None or not user.active:
            return None
        return CurrentUser(
            id=user.id,
            username=user.username,
            display_name=user.display_name,
            roles=[Role(r) for r in user.roles],
        )


def current_user(user: Annotated[CurrentUser | None, Depends(optional_user)]) -> CurrentUser:
    if user is None:
        raise HTTPException(401, "Accesso richiesto: entra con il tuo utente")
    return user


def get_user(user: Annotated[CurrentUser, Depends(current_user)]) -> str:
    """The name that signs changesets and versions."""
    return user.signature


def requires(role: Role, *, writes_only: bool = False) -> Callable[..., CurrentUser]:
    """Router dependency: the role is needed for every request, or only for those that change data."""

    def check(request: Request, user: Annotated[CurrentUser, Depends(current_user)]) -> CurrentUser:
        if writes_only and request.method in ("GET", "HEAD", "OPTIONS"):
            return user
        if not user.has(role):
            raise HTTPException(403, f"Serve il ruolo {ROLE_NAMES[role]}")
        return user

    return check


SessionDep = Annotated[Session, Depends(get_session)]
TenantDep = Annotated[UUID, Depends(get_tenant_id)]
MethodologyDep = Annotated[Methodology, Depends(get_methodology)]
UserDep = Annotated[str, Depends(get_user)]
CurrentUserDep = Annotated[CurrentUser, Depends(current_user)]
FactoryDep = Annotated[SessionFactory, Depends(get_session_factory)]
