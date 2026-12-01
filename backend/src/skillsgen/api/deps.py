"""Request dependencies. M1: single tenant and a user name from the X-User header;
M3 replaces both with the OIDC token (Keycloak) and the tenant claim."""

from collections.abc import Callable, Iterator
from contextlib import AbstractContextManager
from typing import Annotated
from uuid import UUID

from fastapi import Depends, Header
from sqlalchemy.orm import Session

from skillsgen.core.config import get_settings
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


def get_user(x_user: Annotated[str | None, Header()] = None) -> str:
    return x_user or "utente"


SessionDep = Annotated[Session, Depends(get_session)]
TenantDep = Annotated[UUID, Depends(get_tenant_id)]
MethodologyDep = Annotated[Methodology, Depends(get_methodology)]
UserDep = Annotated[str, Depends(get_user)]
FactoryDep = Annotated[SessionFactory, Depends(get_session_factory)]
