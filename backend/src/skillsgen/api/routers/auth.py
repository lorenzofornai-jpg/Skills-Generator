"""Sign in, sign out, first administrator, and user management (administrators only)."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel

from skillsgen.accounts import (
    AccountError,
    CurrentUser,
    LoginThrottle,
    UserIn,
    UserOut,
    UserPatch,
    authenticate,
    create_user,
    issue_session,
    list_users,
    setup_required,
    update_user,
)
from skillsgen.api.deps import (
    SESSION_COOKIE,
    CurrentUserDep,
    SessionDep,
    TenantDep,
    optional_user,
    requires,
)
from skillsgen.core.config import get_settings
from skillsgen.domain.models import Role

router = APIRouter(prefix="/api/auth", tags=["auth"])
users_router = APIRouter(prefix="/api/users", tags=["users"], dependencies=[Depends(requires(Role.ADMIN))])
throttle = LoginThrottle()


class AuthStatus(BaseModel):
    mode: str
    setup_required: bool
    user: CurrentUser | None


class LoginIn(BaseModel):
    username: str
    password: str


class SetupIn(BaseModel):
    username: str
    display_name: str
    email: str = ""
    password: str


def _set_cookie(response: Response, request: Request, user_id: UUID, tenant: UUID) -> None:
    hours = get_settings().session_hours
    https = request.headers.get("x-forwarded-proto", request.url.scheme) == "https"
    response.set_cookie(
        SESSION_COOKIE,
        issue_session(user_id, tenant, hours),
        max_age=hours * 3600,
        httponly=True,
        secure=https,
        samesite="lax",
        path="/",
    )


@router.get("/status", response_model=AuthStatus)
def status(session: SessionDep, user: Annotated[CurrentUser | None, Depends(optional_user)]) -> AuthStatus:
    mode = get_settings().auth_mode
    return AuthStatus(mode=mode, setup_required=mode == "local" and setup_required(session), user=user)


@router.post("/setup", response_model=CurrentUser)
def setup(
    body: SetupIn, request: Request, response: Response, session: SessionDep, tenant: TenantDep
) -> CurrentUser:
    """Only while no user exists: the first account is an administrator with every role."""
    if not setup_required(session):
        raise HTTPException(409, "L'amministratore esiste già: entra con il tuo utente")
    try:
        user = create_user(
            session,
            tenant,
            UserIn(
                username=body.username,
                display_name=body.display_name,
                email=body.email,
                password=body.password,
                roles=list(Role),
            ),
        )
    except AccountError as exc:
        raise HTTPException(422, str(exc)) from exc
    _set_cookie(response, request, user.id, tenant)
    return CurrentUser(id=user.id, username=user.username, display_name=user.display_name, roles=user.roles)


@router.post("/login", response_model=CurrentUser)
def login(
    body: LoginIn, request: Request, response: Response, session: SessionDep, tenant: TenantDep
) -> CurrentUser:
    name = body.username.strip().lower()
    if throttle.blocked(name):
        raise HTTPException(429, "Troppi tentativi: riprova tra un minuto")
    user = authenticate(session, name, body.password)
    if user is None:
        throttle.failed(name)
        raise HTTPException(401, "Nome utente o password non corretti")
    throttle.succeeded(name)
    _set_cookie(response, request, user.id, tenant)
    return CurrentUser(
        id=user.id,
        username=user.username,
        display_name=user.display_name,
        roles=[Role(r) for r in user.roles],
    )


@router.post("/logout", status_code=204)
def logout(response: Response) -> None:
    response.delete_cookie(SESSION_COOKIE, path="/")


@users_router.get("", response_model=list[UserOut])
def get_users(session: SessionDep) -> list[UserOut]:
    return list_users(session)


@users_router.post("", response_model=UserOut, status_code=201)
def post_user(body: UserIn, session: SessionDep, tenant: TenantDep) -> UserOut:
    try:
        return create_user(session, tenant, body)
    except AccountError as exc:
        raise HTTPException(422, str(exc)) from exc


@users_router.patch("/{user_id}", response_model=UserOut)
def patch_user(user_id: UUID, body: UserPatch, session: SessionDep, me: CurrentUserDep) -> UserOut:
    try:
        return update_user(session, user_id, body, me)
    except AccountError as exc:
        raise HTTPException(422, str(exc)) from exc
