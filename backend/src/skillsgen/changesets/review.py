"""Review of changesets: read model for the UI and per-operation decisions."""

from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from skillsgen.domain.models import (
    Changeset,
    ChangesetStatus,
    Decision,
    Document,
    DocumentVersion,
    Operation,
    Risk,
    Skill,
    SkillElement,
    TaxonomyNode,
)


class OperationView(BaseModel):
    id: UUID
    seq: int
    op_type: str
    target_type: str
    group: str  # skill (or node) the operation belongs to, for grouping in the UI
    label: str  # short human description
    payload: dict[str, Any]
    before: dict[str, Any] | None
    risk: Risk
    decision: Decision
    confidence: float
    rationale: str
    applied: bool


class ChangesetCounts(BaseModel):
    total: int = 0
    pending: int = 0
    approved: int = 0
    rejected: int = 0
    applied: int = 0
    high_risk_pending: int = 0


class ChangesetView(BaseModel):
    id: UUID
    origin: str
    status: ChangesetStatus
    summary: str
    notes: list[str] = []  # extraction quality notes for the reviewer
    created_by: str
    created_at: datetime
    document: str | None
    counts: ChangesetCounts


class ChangesetDetail(ChangesetView):
    operations: list[OperationView]


def _counts(ops: list[Operation]) -> ChangesetCounts:
    c = ChangesetCounts(total=len(ops))
    for op in ops:
        if op.applied_at is not None:
            c.applied += 1
        if op.decision is Decision.PENDING:
            c.pending += 1
            if op.risk is Risk.HIGH:
                c.high_risk_pending += 1
        elif op.decision is Decision.REJECTED:
            c.rejected += 1
        else:
            c.approved += 1
    return c


def _document_label(session: Session, cs: Changeset) -> str | None:
    if cs.document_version_id is None:
        return None
    row = session.execute(
        select(Document.code, Document.title, DocumentVersion.version_label)
        .join(DocumentVersion, DocumentVersion.document_id == Document.id)
        .where(DocumentVersion.id == cs.document_version_id)
    ).first()
    return f"{row[0] or row[1]} v{row[2]}" if row else None


def _ops(session: Session, cs_id: UUID) -> list[Operation]:
    return list(
        session.scalars(select(Operation).where(Operation.changeset_id == cs_id).order_by(Operation.seq))
    )


def list_changesets(session: Session, status: ChangesetStatus | None = None) -> list[ChangesetView]:
    stmt = select(Changeset).order_by(Changeset.created_at.desc())
    if status is not None:
        stmt = stmt.where(Changeset.status == status)
    return [
        ChangesetView(
            id=cs.id,
            origin=cs.origin.value,
            status=cs.status,
            summary=cs.summary,
            notes=list(cs.notes or []),
            created_by=cs.created_by,
            created_at=cs.created_at,
            document=_document_label(session, cs),
            counts=_counts(_ops(session, cs.id)),
        )
        for cs in session.scalars(stmt.limit(200))
    ]


def changeset_detail(session: Session, cs_id: UUID) -> ChangesetDetail | None:
    cs = session.get(Changeset, cs_id)
    if cs is None:
        return None
    ops = _ops(session, cs.id)
    ref_titles = {
        op.payload.get("target_ref"): op.payload.get("title") or op.payload.get("name")
        for op in ops
        if op.op_type in ("create_skill", "create_node")
    }

    def skill_title(skill_id: str | UUID | None) -> str:
        if not skill_id:
            return "?"
        skill = session.get(Skill, UUID(str(skill_id)))
        return f"{skill.title} ({skill.code})" if skill else "?"

    views = []
    for op in ops:
        p = op.payload
        if op.op_type == "create_node":
            group, label = "Tassonomia", f"Nuovo nodo «{p['name']}»"
        elif op.op_type == "rename_node":
            node = session.get(TaxonomyNode, op.target_id) if op.target_id else None
            group, label = "Tassonomia", f"Rinomina {node.code if node else ''} in «{p['name']}»"
        elif op.op_type in ("move_node", "deprecate_node", "update_node"):
            node = session.get(TaxonomyNode, op.target_id) if op.target_id else None
            name = (op.before or {}).get("name") or (node.name if node else "?")
            verb = {"move_node": "Sposta", "deprecate_node": "Elimina", "update_node": "Modifica"}[op.op_type]
            group, label = "Tassonomia", f"{verb} «{name}»"
        elif op.op_type == "deprecate_skill":
            group, label = skill_title(op.target_id), "Elimina la skill"
        elif op.op_type == "create_skill":
            group, label = p["title"], f"Nuova skill «{p['title']}» ({p['type']})"
        elif op.op_type == "update_skill":
            group, label = skill_title(op.target_id), f"Modifica {', '.join(p.get('fields', {}))}"
        elif op.op_type == "add_element":
            group = ref_titles.get(p.get("skill_ref")) or skill_title(p.get("skill_id"))
            label = f"[{p['section']}] {p['text']}"
        else:  # operations on an existing element
            element = session.get(SkillElement, op.target_id) if op.target_id else None
            group = skill_title(element.skill_id) if element else "?"
            if element is None:
                label = op.op_type
            elif op.op_type == "flag_conflict":
                label = f"Conflitto su [{element.key}] {element.text}"
            elif op.op_type in ("update_element", "suggest_element_change") and "text" in p:
                label = f"[{element.key}] {p['text']}"
            elif op.op_type == "update_element_source":
                docs = ", ".join(sorted({s["document_code"] for s in p.get("sources", [])})) or "—"
                label = f"[{element.key}] {element.text}  ← fonte {docs}"
            else:
                label = f"[{element.key}] {element.text}"
        views.append(
            OperationView(
                id=op.id,
                seq=op.seq,
                op_type=op.op_type,
                target_type=op.target_type,
                group=str(group),
                label=label,
                payload=p,
                before=op.before,
                risk=op.risk,
                decision=op.decision,
                confidence=op.confidence,
                rationale=op.rationale,
                applied=op.applied_at is not None,
            )
        )
    return ChangesetDetail(
        id=cs.id,
        origin=cs.origin.value,
        status=cs.status,
        summary=cs.summary,
        notes=list(cs.notes or []),
        created_by=cs.created_by,
        created_at=cs.created_at,
        document=_document_label(session, cs),
        counts=_counts(ops),
        operations=views,
    )


class ReviewError(ValueError):
    pass


def set_resolution(session: Session, cs_id: UUID, op_id: UUID, resolution: str) -> None:
    """Choose which statement wins in a conflict (before approving it)."""
    if resolution not in ("candidate", "existing"):
        raise ReviewError("resolution must be 'candidate' or 'existing'")
    op = session.get(Operation, op_id)
    if op is None or op.changeset_id != cs_id or op.op_type != "flag_conflict":
        raise ReviewError("Conflict operation not found")
    if op.applied_at is not None:
        raise ReviewError("Operation already applied")
    op.payload = {**op.payload, "resolution": resolution}
    session.flush()


def decide(
    session: Session,
    cs_id: UUID,
    decision: Decision,
    *,
    operation_ids: list[UUID] | None = None,
    only_risk: Risk | None = None,
) -> int:
    """Set the decision on not yet applied operations: named ones, or in bulk the still pending ones."""
    if decision not in (Decision.APPROVED, Decision.REJECTED, Decision.PENDING):
        raise ReviewError("Decision must be approved, rejected or pending")
    cs = session.get(Changeset, cs_id)
    if cs is None:
        raise ReviewError("Changeset not found")
    changed = 0
    for op in _ops(session, cs_id):
        if op.applied_at is not None:
            continue
        if operation_ids is not None and op.id not in operation_ids:
            continue
        if operation_ids is None and op.decision is not Decision.PENDING:
            continue  # a bulk action ("approve low risk", "approve group") never overrides a decision taken
        if only_risk is not None and op.risk is not only_risk:
            continue
        op.decision = decision
        changed += 1
    if cs.status is ChangesetStatus.OPEN:
        cs.status = ChangesetStatus.IN_REVIEW
    session.flush()
    return changed
