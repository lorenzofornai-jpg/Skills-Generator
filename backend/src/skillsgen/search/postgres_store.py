"""SkillStore on Postgres, scoped to one tenant and (optionally) to branches of the taxonomy.

Search is hybrid: lexical (pg_trgm word similarity + full-text) and, when an embedder is configured and the
index is filled, semantic (pgvector cosine on skills and on their elements). Weights from the methodology.
"""

from collections.abc import Callable
from contextlib import AbstractContextManager
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

from sqlalchemy import ColumnElement, Float, String, cast, func, literal, or_, select
from sqlalchemy.orm import Session

from skillsgen.domain.models import (
    Chunk,
    Document,
    DocumentVersion,
    ElementSource,
    ElementStatus,
    Entity,
    EntityLink,
    NodeAlias,
    NodeStatus,
    Section,
    Skill,
    SkillElement,
    SkillNodeLink,
    SkillOutcome,
    SkillResource,
    SkillStatus,
    SkillVersion,
    TaxonomyNode,
    node_code_is,
)
from skillsgen.domain.schemas import NodeRef, SkillCard, SkillDocument
from skillsgen.llm import Embedder
from skillsgen.methodology import Methodology, default_methodology
from skillsgen.skills.repository import load_skill_document, node_ref

SessionFactory = Callable[[], AbstractContextManager[Session]]


@dataclass
class StoreScope:
    include_drafts: bool = False
    node_codes: list[str] = field(default_factory=list)  # empty = whole taxonomy
    profile_id: Any = None  # recorded on outcomes
    instructions_only: bool = True  # agents: only skills declared for execution; the web app sees all


def _card(sk: Skill, path: str, score: float) -> SkillCard:
    return SkillCard(
        code=sk.code,
        name=sk.name,
        trigger_description=sk.trigger_description,
        node_path=path,
        type=sk.type,
        version=sk.version,
        score=round(score, 3),
    )


class PostgresSkillStore:
    def __init__(
        self,
        session_factory: SessionFactory,
        *,
        include_drafts: bool = False,
        methodology: Methodology | None = None,
        embedder: Embedder | None = None,
        scope: StoreScope | None = None,
    ) -> None:
        self._session = session_factory
        self.scope = scope or StoreScope(include_drafts=include_drafts)
        self.m = methodology or default_methodology()
        self.embedder = embedder
        lex = self.m.search.get("lexical_weights", {})
        self.w_trigram = float(lex.get("trigram", 0.7))
        self.w_fulltext = float(lex.get("fulltext", 0.3))
        hybrid = self.m.search.get("hybrid_weights", {})
        self.w_sem = float(hybrid.get("semantic", 0.6))
        self.w_lex = float(hybrid.get("lexical", 0.4))

    @property
    def no_match_threshold(self) -> float:
        key = "no_match_threshold" if self.embedder else "no_match_threshold_lexical"
        return float(self.m.search.get(key, 0.2))

    # ------------------------------------------------------------------ scope

    def _visible(self) -> list[SkillStatus]:
        if self.scope.include_drafts:
            return [SkillStatus.PUBLISHED, SkillStatus.DRAFT]
        return [SkillStatus.PUBLISHED]

    def _scope_paths(self, s: Session) -> list[str] | None:
        if not self.scope.node_codes:
            return None
        return list(s.scalars(select(TaxonomyNode.path).where(node_code_is(*self.scope.node_codes))))

    @staticmethod
    def _under(paths: list[str]) -> ColumnElement[bool]:
        return or_(*[TaxonomyNode.path.op("<@")(cast(literal(p), TaxonomyNode.path.type)) for p in paths])

    def _skill_query(self, s: Session, *columns: Any, for_validation: bool = False) -> Any:
        stmt = (
            select(Skill, TaxonomyNode.path, *columns)
            .join(SkillNodeLink, (SkillNodeLink.skill_id == Skill.id) & (SkillNodeLink.role == "primary"))
            .join(TaxonomyNode, TaxonomyNode.id == SkillNodeLink.node_id)
            .where(Skill.status.in_(self._visible()), Skill.merged_into_id.is_(None))
        )
        if for_validation:  # rules checked before acting or delivering
            stmt = stmt.where(
                or_(Skill.usage_execute, Skill.usage_validate_action, Skill.usage_validate_output)
            )
        elif self.scope.instructions_only:  # a validation-only skill is not served as instructions
            stmt = stmt.where(Skill.usage_execute.is_(True))
        paths = self._scope_paths(s)
        if paths is not None:
            stmt = stmt.where(self._under(paths)) if paths else stmt.where(literal(False))
        return stmt

    def _visible_skill(self, s: Session, code: str, for_validation: bool = False) -> Skill | None:
        skill = s.scalar(select(Skill).where(Skill.code == code))
        while skill is not None and skill.merged_into_id is not None:  # follow redirects
            skill = s.get(Skill, skill.merged_into_id)
        if skill is None:
            return None
        row = s.execute(
            self._skill_query(s, for_validation=for_validation).where(Skill.id == skill.id)
        ).first()
        return skill if row else None

    # ------------------------------------------------------------------ search

    def search(self, query: str, *, top_k: int, node_code: str | None = None) -> list[SkillCard]:
        with self._session() as s:
            body = (
                select(SkillElement.skill_id, func.string_agg(SkillElement.text, " ").label("body"))
                .where(SkillElement.status == ElementStatus.ACTIVE)
                .group_by(SkillElement.skill_id)
                .subquery()
            )
            doc = (
                Skill.title
                + literal(" ")
                + Skill.trigger_description
                + literal(" ")
                + func.coalesce(cast(Skill.trigger_tests, String), "")
            )
            q = cast(literal(query), String)
            body_text = func.coalesce(body.c.body, "")
            lexical = (
                func.greatest(func.word_similarity(q, doc), func.word_similarity(q, body_text) * 0.8)
                * self.w_trigram
                + func.ts_rank(
                    func.to_tsvector("simple", doc + literal(" ") + body_text),
                    func.plainto_tsquery("simple", q),
                    32,
                )
                * self.w_fulltext
            )
            score: Any = lexical
            elem = None
            if self.embedder is not None:
                qv = self.embedder.embed([query], input_type="query")[0]
                elem = (
                    select(
                        SkillElement.skill_id,
                        func.max(1 - SkillElement.embedding.cosine_distance(qv)).label("sim"),
                    )
                    .where(SkillElement.status == ElementStatus.ACTIVE, SkillElement.embedding.is_not(None))
                    .group_by(SkillElement.skill_id)
                    .subquery()
                )
                skill_sim = func.coalesce(1 - Skill.embedding.cosine_distance(qv), 0)
                semantic = func.greatest(skill_sim, func.coalesce(elem.c.sim, 0) * 0.9)
                score = semantic * self.w_sem + lexical * self.w_lex
            stmt = self._skill_query(s, cast(score, Float).label("score")).outerjoin(
                body, body.c.skill_id == Skill.id
            )
            if elem is not None:
                stmt = stmt.outerjoin(elem, elem.c.skill_id == Skill.id)
            if node_code:
                root = s.scalar(select(TaxonomyNode.path).where(node_code_is(node_code)))
                if root is None:
                    return []
                stmt = stmt.where(self._under([root]))
            stmt = stmt.order_by(cast(score, Float).desc()).limit(top_k)
            return [_card(sk, path, float(sc or 0)) for sk, path, sc in s.execute(stmt).all()]

    # ------------------------------------------------------------------ reading

    def get(
        self, code: str, version: str | None = None, *, for_validation: bool = False
    ) -> SkillDocument | None:
        with self._session() as s:
            skill = self._visible_skill(s, code, for_validation)
            if skill is None:
                return None
            if version and version != skill.version:
                snap = s.scalar(
                    select(SkillVersion.snapshot).where(
                        SkillVersion.skill_id == skill.id, SkillVersion.version == version
                    )
                )
                return SkillDocument.model_validate(snap) if snap else None
            return load_skill_document(s, skill)

    def children(self, node_code: str | None) -> list[NodeRef]:
        with self._session() as s:
            paths = self._scope_paths(s)
            stmt = select(TaxonomyNode).where(TaxonomyNode.status == NodeStatus.ACTIVE)
            if node_code is None:
                if paths is not None:  # a scoped profile starts at its own branches
                    return [node_ref(n) for n in s.scalars(stmt.where(TaxonomyNode.path.in_(paths)))]
                stmt = stmt.where(TaxonomyNode.parent_id.is_(None))
            else:
                parent = s.scalar(select(TaxonomyNode).where(node_code_is(node_code)))
                if parent is None:
                    return []
                stmt = stmt.where(TaxonomyNode.parent_id == parent.id)
                if paths is not None:
                    stmt = stmt.where(self._under(paths))
            return [node_ref(n) for n in s.scalars(stmt.order_by(TaxonomyNode.code))]

    def changed_since(self, since: datetime) -> list[SkillCard]:
        with self._session() as s:
            rows = s.execute(self._skill_query(s).where(Skill.updated_at >= since).order_by(Skill.updated_at))
            return [_card(sk, path, 1.0) for sk, path in rows.all()]

    def resource(self, code: str, name: str) -> str | None:
        with self._session() as s:
            skill = self._visible_skill(s, code)
            if skill is None:
                return None
            return s.scalar(
                select(SkillResource.content).where(
                    SkillResource.skill_id == skill.id, SkillResource.name == name
                )
            )

    def resolve_term(self, term: str, limit: int = 5) -> list[dict[str, Any]]:
        """Glossary elements, cross-cutting entities and node aliases matching the term."""
        with self._session() as s:
            q = cast(literal(term), String)
            sim = func.word_similarity(q, SkillElement.text)
            glossary = s.execute(
                self._skill_query(s, SkillElement.text, sim.label("sim"))
                .join(SkillElement, SkillElement.skill_id == Skill.id)
                .where(SkillElement.section == Section.GLOSSARY, SkillElement.status == ElementStatus.ACTIVE)
                .order_by(sim.desc())
                .limit(limit)
            ).all()
            out: list[dict[str, Any]] = [
                {"kind": "glossary", "text": text, "skill": sk.code, "score": round(float(sc), 3)}
                for sk, _, text, sc in glossary
                if sc >= 0.3
            ]
            esim = func.word_similarity(q, Entity.name)
            entities = s.execute(select(Entity, esim.label("sim")).order_by(esim.desc()).limit(limit)).all()
            out += [
                {
                    "kind": e.kind.value,
                    "name": e.name,
                    "description": e.description,
                    "score": round(float(sc), 3),
                }
                for e, sc in entities
                if sc >= 0.4
            ]
            aliases = s.execute(
                select(NodeAlias.alias, TaxonomyNode.code, TaxonomyNode.name)
                .join(TaxonomyNode, TaxonomyNode.id == NodeAlias.node_id)
                .where(func.word_similarity(q, NodeAlias.alias) >= 0.5)
            ).all()
            out += [{"kind": "alias", "alias": a, "node": c, "current_name": n} for a, c, n in aliases]
            return out

    def process_context(self, code: str) -> dict[str, Any] | None:
        """Where the skill sits: process, previous/next phase, roles, systems, business objects, KPIs."""
        with self._session() as s:
            skill = self._visible_skill(s, code)
            if skill is None:
                return None
            doc = load_skill_document(s, skill)
            node = s.scalar(select(TaxonomyNode).where(TaxonomyNode.code == doc.primary_node.code))
            # the process: the node itself or its nearest ancestor of kind "process"
            process = node
            while process is not None and process.kind != "process" and process.parent_id is not None:
                parent_node = s.get(TaxonomyNode, process.parent_id)
                if parent_node is None or parent_node.kind == "domain":
                    break
                process = parent_node
            subprocess = node if node is not None and node.kind == "subprocess" else None
            # phases: the composite skill (sub-process or process) that invokes this skill
            orchestrator = s.scalars(
                select(SkillElement.skill_id)
                .join(Skill, Skill.id == SkillElement.skill_id)
                .where(
                    SkillElement.status == ElementStatus.ACTIVE,
                    SkillElement.structured["invoke_skill"].astext == code,
                    Skill.status != SkillStatus.DEPRECATED,
                )
            ).first()
            phases: list[str] = []
            if orchestrator is not None:
                steps = s.scalars(
                    select(SkillElement)
                    .where(SkillElement.skill_id == orchestrator, SkillElement.status == ElementStatus.ACTIVE)
                    .order_by(SkillElement.position)
                )
                phases = [
                    str((e.structured or {})["invoke_skill"])
                    for e in steps
                    if (e.structured or {}).get("invoke_skill")
                ]
            pos = phases.index(code) if code in phases else None
            element_ids = [
                e.id for e in s.scalars(select(SkillElement).where(SkillElement.skill_id == skill.id))
            ]
            entities = s.execute(
                select(Entity.kind, Entity.name)
                .join(EntityLink, EntityLink.entity_id == Entity.id)
                .where(EntityLink.target_type == "element", EntityLink.target_id.in_(element_ids))
                .distinct()
            ).all()

            def names(kind: str) -> list[str]:
                return sorted({n for k, n in entities if k.value == kind})

            return {
                "skill": code,
                "node": doc.primary_node.model_dump(),
                "process": node_ref(process).model_dump() if process else None,
                "subprocess": node_ref(subprocess).model_dump() if subprocess else None,
                "previous_phase": phases[pos - 1] if pos else None,
                "next_phase": phases[pos + 1] if pos is not None and pos + 1 < len(phases) else None,
                "roles": names("role"),
                "systems": names("system"),
                "business_objects": names("business_object"),
                "kpis": [e.text for e in doc.elements if e.kind == "kpi"],
            }

    def sources(
        self, code: str, keys: list[str] | None = None, excerpt_chars: int = 400
    ) -> list[dict[str, Any]] | None:
        with self._session() as s:
            skill = self._visible_skill(s, code)
            if skill is None:
                return None
            stmt = (
                select(
                    SkillElement.key,
                    ElementSource.support,
                    Document.code,
                    Document.title,
                    DocumentVersion.version_label,
                    Chunk.locator,
                    Chunk.text,
                )
                .join(ElementSource, ElementSource.element_id == SkillElement.id)
                .join(Chunk, Chunk.id == ElementSource.chunk_id)
                .join(DocumentVersion, DocumentVersion.id == Chunk.document_version_id)
                .join(Document, Document.id == DocumentVersion.document_id)
                .where(SkillElement.skill_id == skill.id, SkillElement.status == ElementStatus.ACTIVE)
                .order_by(SkillElement.position)
            )
            if keys:
                stmt = stmt.where(SkillElement.key.in_(keys))
            return [
                {
                    "element": key,
                    "support": support,
                    "document": dcode,
                    "title": title,
                    "version": version,
                    "locator": locator,
                    "excerpt": text[:excerpt_chars] + ("…" if len(text) > excerpt_chars else ""),
                }
                for key, support, dcode, title, version, locator, text in s.execute(stmt).all()
            ]

    def record_outcome(self, code: str, version: str, outcome: str, missing_info: str, notes: str) -> bool:
        with self._session() as s:
            skill = self._visible_skill(s, code)
            if skill is None:
                return False
            s.add(
                SkillOutcome(
                    tenant_id=skill.tenant_id,
                    skill_id=skill.id,
                    version=version,
                    outcome=outcome,
                    missing_info=missing_info,
                    notes=notes,
                    profile_id=self.scope.profile_id,
                )
            )
            return True
