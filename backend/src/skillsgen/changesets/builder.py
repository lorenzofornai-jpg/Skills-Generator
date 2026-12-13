"""Turn a composition + taxonomy proposal into a changeset, reconciling it with what already exists.

1. Each draft skill finds its target: an existing skill with the same activity name, or the existing skill
   that already holds most of its elements (content match). Otherwise it is created.
2. Each element of a matched skill is compared with that skill's elements (matching + adjudicator) and the
   decision matrix turns the judgement into an operation: source update, modification (or suggestion if
   locked), conflict between sources, or addition.
3. For a new version of a document: elements whose chunk did not change get their sources moved to the new
   version automatically; elements whose chunk changed or disappeared and were not matched become obsolete.
"""

from dataclasses import dataclass, field
from typing import Any
from uuid import UUID

from pydantic import BaseModel, Field

from skillsgen.changesets.operations import OpType
from skillsgen.domain.models import ChangesetOrigin, Decision, Risk, SkillType
from skillsgen.llm import Embedder
from skillsgen.methodology import Methodology
from skillsgen.reconciliation import MatchClass, MatchOutcome, decide
from skillsgen.reconciliation.matching import (
    Adjudicator,
    ElementView,
    ExistingRef,
    HeuristicAdjudicator,
    best_match,
)
from skillsgen.skills import Composition, DraftElement, DraftSource, SkillDraft, activity_similarity
from skillsgen.taxonomy import TaxonomyProposal


class ExistingElement(BaseModel):
    id: UUID
    section: str
    text: str
    kind: str = "item"
    structured: dict[str, Any] | None = None
    locked: bool = False
    source_versions: dict[str, str] = Field(default_factory=dict)  # document code -> version
    embedding: list[float] | None = None


class ExistingSkill(BaseModel):
    id: UUID
    code: str
    title: str
    primary_node_id: UUID | None
    type: SkillType | None = None
    elements: list[ExistingElement] = Field(default_factory=list)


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
    notes: list[str] = Field(default_factory=list)  # extraction quality notes shown in the review
    # refs of this proposal resolved to objects that already exist (skill/node ref -> id)
    existing_refs: dict[str, UUID] = Field(default_factory=dict)

    def count(self, op_type: OpType) -> int:
        return sum(1 for o in self.operations if o.op_type is op_type)


@dataclass
class VersionContext:
    """New version of an already ingested document."""

    document_code: str
    # elements whose chunk is unchanged: their sources move to the new version
    moved_sources: dict[UUID, list[DraftSource]] = field(default_factory=dict)
    # elements whose chunk was modified or removed -> supported by other documents too?
    affected: dict[UUID, bool] = field(default_factory=dict)


@dataclass
class SourceContext:
    document_code: str
    authority_rank: int = 50
    ranks: dict[str, int] = field(default_factory=dict)  # authority rank of every known document


def _match_by_name(title: str, candidates: list[tuple[str, Any]], threshold: int) -> Any | None:
    scored = [(activity_similarity(title, name), obj) for name, obj in candidates]
    best = max(scored, key=lambda x: x[0], default=None)
    return best[1] if best and best[0] >= threshold else None


def _view(el: DraftElement, embedding: list[float] | None = None) -> ElementView:
    return ElementView(
        section=el.section.value,
        kind=el.kind,
        text=el.text,
        structured=el.structured,
        documents=frozenset(s.document_code for s in el.sources),
        embedding=tuple(embedding) if embedding is not None else None,
    )


def _refs(skill: ExistingSkill) -> list[ExistingRef]:
    return [
        ExistingRef(
            id=e.id,
            skill_id=skill.id,
            view=ElementView(
                e.section,
                e.kind,
                e.text,
                e.structured,
                frozenset(e.source_versions),
                tuple(e.embedding) if e.embedding is not None else None,
            ),
            locked=e.locked,
            source_versions=e.source_versions,
        )
        for e in skill.elements
    ]


def _match_by_content(
    draft: SkillDraft, skills: list[ExistingSkill], threshold: float
) -> ExistingSkill | None:
    """The existing skill that already contains at least half of the draft's elements."""
    best: tuple[int, ExistingSkill] | None = None
    for skill in skills:
        pool = _refs(skill)
        hits = 0
        for el in draft.elements:
            m = best_match(_view(el), pool, set())
            if m and m[1] >= threshold:
                hits += 1
        if hits and (best is None or hits > best[0]):
            best = (hits, skill)
    if best and best[0] * 2 >= len(draft.elements):
        return best[1]
    return None


class _Builder:
    def __init__(
        self,
        m: Methodology,
        adjudicator: Adjudicator,
        sources: SourceContext,
        version: VersionContext | None,
    ) -> None:
        self.m = m
        self.adjudicator = adjudicator
        self.sources = sources
        self.version = version
        self.review = float(m.reconciliation.get("review_threshold", 0.75))
        self.high_risk: set[str] = set(m.reconciliation.get("high_risk_kinds", []))
        self.high_risk_below = float(m.reconciliation.get("high_risk_below_confidence", 1.01))
        self.ops: list[ProposedOperation] = []
        self.matched: set[UUID] = set()
        self.embeddings: dict[str, list[float]] = {}  # candidate text -> vector (semantic adjudicators)
        self.stats: dict[str, int] = {}

    def add(self, **kw: Any) -> None:
        self.ops.append(ProposedOperation(seq=len(self.ops) + 1, **kw))
        key = kw["op_type"].value
        self.stats[key] = self.stats.get(key, 0) + 1

    def add_element(self, el: DraftElement, target: dict[str, str], rationale: str) -> None:
        self.add(
            op_type=OpType.ADD_ELEMENT,
            target_type="element",
            payload={**el.model_dump(mode="json"), **target},
            risk=self.element_risk(el, existing_skill="skill_id" in target),
            confidence=el.confidence,
            rationale=rationale,
        )

    def element_risk(self, el: DraftElement, *, existing_skill: bool) -> Risk:
        """High only where a reviewer's eye changes the outcome: a rule, threshold, control or role that
        Claude is unsure about (or the checks flagged), or one added to a skill already in use. A confident,
        grounded rule of a new skill is low: still reviewed, but not drowned among the rest."""
        if el.kind not in self.high_risk:
            return Risk.LOW
        if existing_skill or el.confidence < self.high_risk_below:
            return Risk.HIGH
        return Risk.LOW

    def _rank(self, docs: list[str] | set[str] | frozenset[str]) -> int:
        return max((self.sources.ranks.get(d, 50) for d in docs), default=0)

    def reconcile_element(self, el: DraftElement, skill: ExistingSkill, pool: list[ExistingRef]) -> None:
        view = _view(el, self.embeddings.get(el.text))
        if el.structured and "invoke_skill" in el.structured:
            # orchestration step of a composite skill: only new phases matter
            if any(r.view.text.lower() == el.text.lower() for r in pool):
                return
            self.add_element(el, {"skill_id": str(skill.id)}, f"Nuova fase per {skill.code}")
            return
        found = best_match(view, pool, self.matched, semantic=self.adjudicator.semantic)
        if found is None or found[1] < self.review - 0.15:
            self.add_element(el, {"skill_id": str(skill.id)}, f"Nuovo elemento per {skill.code}")
            return
        existing, similarity = found
        judgement = self.adjudicator.judge(view, existing, similarity)
        if judgement.match_class is MatchClass.NEW:
            self.add_element(el, {"skill_id": str(skill.id)}, f"Nuovo elemento per {skill.code}")
            return
        self.matched.add(existing.id)
        outcome = MatchOutcome(
            judgement.match_class, existing.view.kind, existing.locked, judgement.confidence
        )
        proposed = decide(outcome, self.m)
        if proposed.op_type is None:
            return
        sources = [s.model_dump() for s in el.sources]
        same_doc = self.sources.document_code in existing.source_versions
        replace = {"replace_document": self.sources.document_code} if same_doc else {}
        rationale = f"{judgement.rationale} ({judgement.match_class.value}, similarità {similarity:.2f})"
        before = {"text": existing.view.text, "structured": existing.view.structured}

        if proposed.op_type is OpType.UPDATE_ELEMENT_SOURCE:
            payload: dict[str, Any] = {"sources": sources, **replace}
            before_data: dict[str, Any] | None = None
        elif proposed.op_type is OpType.FLAG_CONFLICT:
            cand_rank, ex_rank = self._rank(view.documents), self._rank(existing.view.documents)
            take_new = cand_rank >= ex_rank and not existing.locked
            ex_docs = ", ".join(sorted(existing.view.documents)) or "modifica manuale"
            reason = (
                f"{', '.join(sorted(view.documents))} (autorevolezza {cand_rank}) contro "
                f"{ex_docs} (autorevolezza {ex_rank})"
            )
            payload = {
                "candidate": {
                    "text": el.text,
                    "structured": el.structured,
                    "kind": el.kind,
                    "sources": sources,
                },
                "candidate_rank": cand_rank,
                "existing_rank": ex_rank,
                "existing_sources": existing.source_versions,
                "recommendation": "candidate" if take_new else "existing",
                "resolution": "candidate" if take_new else "existing",
                "changed_fields": judgement.changed_fields,
            }
            rationale = f"{judgement.rationale}. {reason}"
            before_data = before
        elif proposed.op_type is OpType.DEPRECATE_ELEMENT:
            payload, before_data = {"reason": judgement.rationale}, before
        else:  # UPDATE_ELEMENT or SUGGEST_ELEMENT_CHANGE
            payload = {"text": el.text, "structured": el.structured, "sources": sources, **replace}
            before_data = before
            if existing.locked:
                rationale = f"Elemento bloccato: solo suggerimento. {rationale}"
        self.add(
            op_type=proposed.op_type,
            target_type="element",
            target_id=existing.id,
            payload=payload,
            before=before_data,
            risk=proposed.risk,
            decision=proposed.decision,
            confidence=judgement.confidence,
            rationale=rationale,
        )

    def version_ops(self, elements_by_id: dict[UUID, ExistingRef]) -> None:
        if self.version is None:
            return
        code = self.version.document_code
        for element_id, new_sources in self.version.moved_sources.items():
            if element_id in self.matched:
                continue
            self.add(
                op_type=OpType.UPDATE_ELEMENT_SOURCE,
                target_type="element",
                target_id=element_id,
                payload={"sources": [s.model_dump() for s in new_sources], "replace_document": code},
                risk=Risk.LOW,
                decision=Decision.AUTO_APPROVED,
                confidence=1.0,
                rationale="Brano invariato nella nuova versione: fonte aggiornata",
            )
        for element_id, other_support in self.version.affected.items():
            if element_id in self.matched or element_id not in elements_by_id:
                continue
            existing = elements_by_id[element_id]
            outcome = MatchOutcome(
                MatchClass.SOURCE_REMOVED, existing.view.kind, existing.locked, 1.0, other_support
            )
            proposed = decide(outcome, self.m)
            if proposed.op_type is None:  # still supported by other documents: drop only this source
                self.add(
                    op_type=OpType.UPDATE_ELEMENT_SOURCE,
                    target_type="element",
                    target_id=element_id,
                    payload={"sources": [], "replace_document": code},
                    risk=Risk.LOW,
                    decision=Decision.AUTO_APPROVED,
                    confidence=1.0,
                    rationale=f"Non più presente in {code}, ma confermato da altre fonti",
                )
                continue
            payload: dict[str, Any] = {"reason": f"Non più presente nella nuova versione di {code}"}
            if proposed.op_type is OpType.SUGGEST_ELEMENT_CHANGE:
                payload["deprecate"] = True
            self.add(
                op_type=proposed.op_type,
                target_type="element",
                target_id=element_id,
                payload=payload,
                before={"text": existing.view.text},
                risk=proposed.risk,
                decision=proposed.decision,
                confidence=1.0,
                rationale=payload["reason"]
                + (" (elemento bloccato: solo suggerimento)" if existing.locked else ""),
            )


def build_changeset(
    composition: Composition,
    taxonomy: TaxonomyProposal,
    methodology: Methodology,
    *,
    existing_skills: list[ExistingSkill] | None = None,
    adjudicator: Adjudicator | None = None,
    sources: SourceContext | None = None,
    version: VersionContext | None = None,
    embedder: Embedder | None = None,
) -> ProposedChangeset:
    existing_skills = existing_skills or []
    threshold = int(methodology.composition.get("activity_merge_threshold", 88))
    b = _Builder(
        methodology,
        adjudicator or HeuristicAdjudicator(methodology),
        sources or SourceContext(composition.document_code),
        version,
    )

    if embedder is not None and b.adjudicator.semantic:
        texts = sorted({el.text for s in composition.skills for el in s.elements})
        b.embeddings = dict(zip(texts, embedder.embed(texts), strict=True)) if texts else {}

    # --- skill targets: by activity name, then by content
    matched_skill: dict[str, ExistingSkill] = {}
    for s in composition.skills:
        # A composite only continues a composite with the same name (the same process or sub-process): its
        # elements are "run skill X" steps, so content says nothing. Activity skills never join a composite.
        is_composite = s.type is SkillType.COMPOSITE
        candidates = [e for e in existing_skills if (e.type is SkillType.COMPOSITE) == is_composite]
        hit = _match_by_name(s.title, [(e.title, e) for e in candidates], threshold)
        if hit is None and candidates and not is_composite:
            hit = _match_by_content(s, candidates, b.review)
        if hit is not None and hit not in matched_skill.values():
            matched_skill[s.ref] = hit

    # --- nodes: existing ones are reused; a sub-process is created only if a new activity skill goes there
    used_nodes = {
        taxonomy.skill_node[s.ref]
        for s in composition.skills
        if s.ref not in matched_skill and s.type is not SkillType.COMPOSITE
    }
    node_ids: dict[str, UUID] = {}
    skipped_nodes: set[str] = set()
    for node in taxonomy.nodes:
        if node.existing_id is not None:
            node_ids[node.ref] = node.existing_id
            continue
        if node.kind == "subprocess" and node.ref not in used_nodes:
            skipped_nodes.add(node.ref)
            continue
        parent: dict[str, Any] = {}
        if node.parent_id is not None:
            parent = {"parent_id": str(node.parent_id)}
        elif node.parent_ref is not None:
            parent = (
                {"parent_id": str(node_ids[node.parent_ref])}
                if node.parent_ref in node_ids
                else {"parent_ref": node.parent_ref}
            )
        b.add(
            op_type=OpType.CREATE_NODE,
            target_type="node",
            target_ref=node.ref,
            payload={"name": node.name, "description": node.description, "kind": node.kind, **parent},
            # where a process goes is a judgement call; a sub-process is a grouping, easy to move later
            risk=Risk.LOW if node.kind == "subprocess" else Risk.HIGH,
            confidence=node.confidence,
            rationale=node.rationale,
        )

    # --- skills and elements
    all_refs: dict[UUID, ExistingRef] = {r.id: r for s in existing_skills for r in _refs(s)}
    for skill in composition.skills:
        existing = matched_skill.get(skill.ref)
        if existing is None and taxonomy.skill_node.get(skill.ref) in skipped_nodes:
            continue  # composite of a sub-process whose activities all exist already
        if existing is None:
            node_ref = taxonomy.skill_node[skill.ref]
            node_target = (
                {"node_id": str(node_ids[node_ref])} if node_ref in node_ids else {"node_ref": node_ref}
            )
            b.add(
                op_type=OpType.CREATE_SKILL,
                target_type="skill",
                target_ref=skill.ref,
                payload={
                    **skill.model_dump(mode="json", exclude={"elements", "ref", "warnings"}),
                    **node_target,
                },
                # the risky content of a skill is in its elements, each with its own risk
                risk=Risk.HIGH if skill.warnings else Risk.LOW,
                confidence=skill.confidence,
                rationale="; ".join(skill.warnings) or "Nuova attività estratta",
            )
            for el in skill.elements:
                b.add_element(el, {"skill_ref": skill.ref}, "Estratto dal documento")
            continue
        pool = _refs(existing)
        for el in skill.elements:
            b.reconcile_element(el, existing, pool)

    b.version_ops(all_refs)

    st = b.stats
    parts = [
        f"{st.get('create_skill', 0)} nuove skills",
        f"{len(matched_skill)} skills esistenti coinvolte",
        f"{st.get('add_element', 0)} nuovi elementi",
    ]
    for key, label in (
        ("update_element", "modifiche"),
        ("suggest_element_change", "suggerimenti su elementi bloccati"),
        ("flag_conflict", "conflitti tra fonti"),
        ("deprecate_element", "elementi obsoleti"),
        ("update_element_source", "aggiornamenti di fonte"),
    ):
        if st.get(key):
            parts.append(f"{st[key]} {label}")
    existing_refs: dict[str, UUID] = {**node_ids, **{r: e.id for r, e in matched_skill.items()}}
    return ProposedChangeset(
        summary=f"{composition.document_code}: " + ", ".join(parts),
        operations=b.ops,
        existing_refs=existing_refs,
    )
