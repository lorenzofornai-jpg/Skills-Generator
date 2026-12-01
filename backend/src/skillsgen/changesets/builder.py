"""Turn a composition + taxonomy proposal into a changeset, reusing what already exists.

M1 reconciliation is name-level: a draft skill whose title matches an existing skill (fuzzy) enriches it
instead of creating a duplicate; elements whose text already exists only add a source. The full
element-level matching of docs/architecture.md (embeddings + LLM adjudication) arrives in M2.
"""

from typing import Any
from uuid import UUID

from pydantic import BaseModel, Field
from rapidfuzz import fuzz

from skillsgen.changesets.operations import OpType
from skillsgen.domain.models import ChangesetOrigin, Decision, Risk
from skillsgen.methodology import Methodology
from skillsgen.skills import Composition, DraftElement, activity_similarity
from skillsgen.taxonomy import TaxonomyProposal


class ExistingElement(BaseModel):
    id: UUID
    section: str
    text: str


class ExistingSkill(BaseModel):
    id: UUID
    code: str
    title: str
    primary_node_id: UUID | None
    elements: list[ExistingElement] = Field(default_factory=list)


class ExistingNode(BaseModel):
    id: UUID
    name: str
    parent_id: UUID | None


class ProposedOperation(BaseModel):
    seq: int
    op_type: OpType
    target_type: str
    target_ref: str | None = None  # new object created in this changeset
    target_id: UUID | None = None  # existing object
    payload: dict[str, Any] = Field(default_factory=dict)
    before: dict[str, Any] | None = None  # previous values, for audit and rollback
    risk: Risk = Risk.HIGH
    decision: Decision = Decision.PENDING
    confidence: float = 0.0
    rationale: str = ""


class ProposedChangeset(BaseModel):
    origin: ChangesetOrigin = ChangesetOrigin.UPLOAD
    summary: str
    operations: list[ProposedOperation] = Field(default_factory=list)
    # refs of this proposal resolved to objects that already exist (skill/node ref -> id)
    existing_refs: dict[str, UUID] = Field(default_factory=dict)

    def count(self, op_type: OpType) -> int:
        return sum(1 for o in self.operations if o.op_type is op_type)


def _match(title: str, candidates: list[tuple[str, Any]], threshold: int) -> Any | None:
    scored = [(activity_similarity(title, name), obj) for name, obj in candidates]
    best = max(scored, key=lambda x: x[0], default=None)
    return best[1] if best and best[0] >= threshold else None


def build_changeset(
    composition: Composition,
    taxonomy: TaxonomyProposal,
    methodology: Methodology,
    *,
    existing_skills: list[ExistingSkill] | None = None,
    existing_nodes: list[ExistingNode] | None = None,
) -> ProposedChangeset:
    existing_skills = existing_skills or []
    existing_nodes = existing_nodes or []
    threshold = int(methodology.composition.get("activity_merge_threshold", 88))
    high_risk: set[str] = set(methodology.reconciliation.get("high_risk_kinds", []))
    ops: list[ProposedOperation] = []

    def add(**kw: Any) -> None:
        ops.append(ProposedOperation(seq=len(ops) + 1, **kw))

    # --- nodes (root matched by name; children follow their skill)
    node_ids: dict[str, UUID] = {}
    roots = [(n.name, n) for n in existing_nodes if n.parent_id is None]
    skill_by_ref = {s.ref: s for s in composition.skills}
    matched_skill: dict[str, ExistingSkill] = {}
    for s in composition.skills:
        hit = _match(s.title, [(e.title, e) for e in existing_skills], threshold)
        if hit is not None:
            matched_skill[s.ref] = hit

    for node in taxonomy.nodes:
        if node.parent_ref is None:
            hit = _match(node.name, roots, threshold)
            if hit is not None:
                node_ids[node.ref] = hit.id
                continue
        else:
            owner = next((r for r, n in taxonomy.skill_node.items() if n == node.ref), None)
            if owner in matched_skill and matched_skill[owner].primary_node_id is not None:
                node_ids[node.ref] = matched_skill[owner].primary_node_id  # type: ignore[assignment]
                continue
        parent: dict[str, Any] = {}
        if node.parent_ref is not None:
            if node.parent_ref in node_ids:
                parent = {"parent_id": str(node_ids[node.parent_ref])}
            else:
                parent = {"parent_ref": node.parent_ref}
        add(
            op_type=OpType.CREATE_NODE,
            target_type="node",
            target_ref=node.ref,
            payload={"name": node.name, "description": node.description, **parent},
            confidence=1.0,
            rationale="Nodo proposto dalla struttura del documento",
        )

    # --- skills and elements
    for ref, skill in skill_by_ref.items():
        node_ref = taxonomy.skill_node[ref]
        existing = matched_skill.get(ref)
        if existing is None:
            node_target = (
                {"node_id": str(node_ids[node_ref])} if node_ref in node_ids else {"node_ref": node_ref}
            )
            add(
                op_type=OpType.CREATE_SKILL,
                target_type="skill",
                target_ref=ref,
                payload={
                    **skill.model_dump(mode="json", exclude={"elements", "ref", "warnings"}),
                    **node_target,
                },
                confidence=skill.confidence,
                rationale="; ".join(skill.warnings) or "Nuova attività estratta",
            )
            for el in skill.elements:
                _add_element(add, el, {"skill_ref": ref}, high_risk)
            continue

        for el in skill.elements:
            same = next(
                (
                    e
                    for e in existing.elements
                    if e.section == el.section.value and fuzz.ratio(e.text.lower(), el.text.lower()) >= 95
                ),
                None,
            )
            if same is not None:
                add(
                    op_type=OpType.UPDATE_ELEMENT_SOURCE,
                    target_type="element",
                    target_id=same.id,
                    payload={"sources": [s.model_dump() for s in el.sources]},
                    risk=Risk.LOW,
                    confidence=1.0,
                    rationale=f"Elemento già presente in {existing.code}: aggiunta fonte",
                )
            else:
                _add_element(
                    add, el, {"skill_id": str(existing.id)}, high_risk, f"Arricchisce {existing.code}"
                )

    n_new = sum(1 for o in ops if o.op_type is OpType.CREATE_SKILL)
    n_el = sum(1 for o in ops if o.op_type is OpType.ADD_ELEMENT)
    summary = (
        f"{composition.document_code}: {n_new} nuove skills, {len(matched_skill)} skills arricchite, "
        f"{n_el} nuovi elementi"
    )
    existing_refs: dict[str, UUID] = {**node_ids, **{r: e.id for r, e in matched_skill.items()}}
    return ProposedChangeset(summary=summary, operations=ops, existing_refs=existing_refs)


def _add_element(
    add: Any, el: DraftElement, target: dict[str, str], high_risk: set[str], rationale: str = ""
) -> None:
    add(
        op_type=OpType.ADD_ELEMENT,
        target_type="element",
        payload={**el.model_dump(mode="json"), **target},
        risk=Risk.HIGH if el.kind in high_risk else Risk.LOW,
        confidence=el.confidence,
        rationale=rationale or "Estratto dal documento",
    )
