"""Review: list changesets, inspect operations, decide, apply."""

from uuid import UUID

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from skillsgen.api.deps import MethodologyDep, SessionDep
from skillsgen.changesets import (
    ChangesetDetail,
    ChangesetView,
    ReviewError,
    apply_changeset,
    changeset_detail,
    decide,
    list_changesets,
)
from skillsgen.domain.models import Changeset, ChangesetStatus, Decision, Risk

router = APIRouter(prefix="/api/changesets", tags=["review"])


class DecisionIn(BaseModel):
    decision: Decision
    operation_ids: list[UUID] | None = None  # None = all pending operations
    only_risk: Risk | None = None  # e.g. approve all low-risk operations


class DecisionOut(BaseModel):
    changed: int


class ApplyIn(BaseModel):
    approve_all: bool = False


class ApplyOut(BaseModel):
    applied: int
    pending: int
    skipped: int
    created_skills: list[str]
    updated_skills: list[str]
    status: ChangesetStatus


@router.get("", response_model=list[ChangesetView])
def get_changesets(session: SessionDep, status: ChangesetStatus | None = None) -> list[ChangesetView]:
    return list_changesets(session, status)


@router.get("/{cs_id}", response_model=ChangesetDetail)
def get_changeset(cs_id: UUID, session: SessionDep) -> ChangesetDetail:
    detail = changeset_detail(session, cs_id)
    if detail is None:
        raise HTTPException(404, "Changeset non trovato")
    return detail


@router.post("/{cs_id}/decisions", response_model=DecisionOut)
def post_decisions(cs_id: UUID, body: DecisionIn, session: SessionDep) -> DecisionOut:
    try:
        changed = decide(
            session, cs_id, body.decision, operation_ids=body.operation_ids, only_risk=body.only_risk
        )
    except ReviewError as exc:
        raise HTTPException(400, str(exc)) from exc
    return DecisionOut(changed=changed)


@router.post("/{cs_id}/apply", response_model=ApplyOut)
def post_apply(cs_id: UUID, body: ApplyIn, session: SessionDep, m: MethodologyDep) -> ApplyOut:
    cs = session.get(Changeset, cs_id)
    if cs is None:
        raise HTTPException(404, "Changeset non trovato")
    result = apply_changeset(session, cs, m, approve_all=body.approve_all)
    return ApplyOut(
        applied=result.applied,
        pending=result.pending,
        skipped=result.skipped,
        created_skills=result.created_skills,
        updated_skills=result.updated_skills,
        status=cs.status,
    )
