"""SkillStore on Postgres. M1: lexical search (pg_trgm word similarity + full-text) on title,
trigger and element text; the semantic leg (pgvector) and reranking arrive with embeddings."""

from collections.abc import Callable
from contextlib import AbstractContextManager
from datetime import datetime

from sqlalchemy import ColumnElement, Float, String, cast, func, literal, select
from sqlalchemy.orm import Session

from skillsgen.domain.models import (
    Skill,
    SkillElement,
    SkillNodeLink,
    SkillStatus,
    SkillVersion,
    TaxonomyNode,
)
from skillsgen.domain.schemas import NodeRef, SkillCard, SkillDocument
from skillsgen.methodology import Methodology, default_methodology
from skillsgen.skills.repository import load_skill_document, node_ref

SessionFactory = Callable[[], AbstractContextManager[Session]]


class PostgresSkillStore:
    def __init__(
        self,
        session_factory: SessionFactory,
        *,
        include_drafts: bool = False,
        methodology: Methodology | None = None,
    ) -> None:
        self._session = session_factory
        self.include_drafts = include_drafts
        weights = (methodology or default_methodology()).search.get("lexical_weights", {})
        self.w_trigram = float(weights.get("trigram", 0.7))
        self.w_fulltext = float(weights.get("fulltext", 0.3))

    def _visible(self) -> list[SkillStatus]:
        return [SkillStatus.PUBLISHED, SkillStatus.DRAFT] if self.include_drafts else [SkillStatus.PUBLISHED]

    def search(self, query: str, *, top_k: int, node_code: str | None = None) -> list[SkillCard]:
        with self._session() as s:
            body = (
                select(SkillElement.skill_id, func.string_agg(SkillElement.text, " ").label("body"))
                .group_by(SkillElement.skill_id)
                .subquery()
            )
            # trigger tests are example requests written to find the skill: they belong in the index
            doc = (
                Skill.title
                + literal(" ")
                + Skill.trigger_description
                + literal(" ")
                + func.coalesce(cast(Skill.trigger_tests, String), "")
            )
            q = cast(literal(query), String)
            # both legs in [0, 1]; ts_rank normalization 32 maps rank to rank / (rank + 1)
            score = (
                func.greatest(
                    func.word_similarity(q, doc),
                    func.word_similarity(q, func.coalesce(body.c.body, "")) * 0.8,
                )
                * self.w_trigram
                + func.ts_rank(
                    func.to_tsvector("simple", doc + literal(" ") + func.coalesce(body.c.body, "")),
                    func.plainto_tsquery("simple", q),
                    32,
                )
                * self.w_fulltext
            ).label("score")
            stmt = (
                select(Skill, TaxonomyNode.path, cast(score, Float))
                .join(SkillNodeLink, (SkillNodeLink.skill_id == Skill.id) & (SkillNodeLink.role == "primary"))
                .join(TaxonomyNode, TaxonomyNode.id == SkillNodeLink.node_id)
                .outerjoin(body, body.c.skill_id == Skill.id)
                .where(Skill.status.in_(self._visible()), Skill.merged_into_id.is_(None))
                .order_by(score.desc())
                .limit(top_k)
            )
            if node_code:
                root = s.scalar(select(TaxonomyNode.path).where(TaxonomyNode.code == node_code))
                if root is None:
                    return []
                stmt = stmt.where(TaxonomyNode.path.op("<@")(cast(literal(root), TaxonomyNode.path.type)))
            return [
                SkillCard(
                    code=sk.code,
                    name=sk.name,
                    trigger_description=sk.trigger_description,
                    node_path=path,
                    type=sk.type,
                    version=sk.version,
                    score=round(float(sc), 3),
                )
                for sk, path, sc in s.execute(stmt).all()
            ]

    def get(self, code: str, version: str | None = None) -> SkillDocument | None:
        with self._session() as s:
            skill = s.scalar(select(Skill).where(Skill.code == code))
            if skill is None:
                return None
            while skill.merged_into_id is not None:  # follow redirects of merged skills
                target = s.get(Skill, skill.merged_into_id)
                if target is None:
                    break
                skill = target
            if version and version != skill.version:
                snap = s.scalar(
                    select(SkillVersion.snapshot).where(
                        SkillVersion.skill_id == skill.id, SkillVersion.version == version
                    )
                )
                return SkillDocument.model_validate(snap) if snap else None
            if skill.status not in self._visible():
                return None
            return load_skill_document(s, skill)

    def children(self, node_code: str | None) -> list[NodeRef]:
        with self._session() as s:
            cond: ColumnElement[bool]
            if node_code is None:
                cond = TaxonomyNode.parent_id.is_(None)
            else:
                parent = s.scalar(select(TaxonomyNode).where(TaxonomyNode.code == node_code))
                if parent is None:
                    return []
                cond = TaxonomyNode.parent_id == parent.id
            return [
                node_ref(n) for n in s.scalars(select(TaxonomyNode).where(cond).order_by(TaxonomyNode.code))
            ]

    def changed_since(self, since: datetime) -> list[SkillCard]:
        with self._session() as s:
            rows = s.execute(
                select(Skill, TaxonomyNode.path)
                .join(SkillNodeLink, (SkillNodeLink.skill_id == Skill.id) & (SkillNodeLink.role == "primary"))
                .join(TaxonomyNode, TaxonomyNode.id == SkillNodeLink.node_id)
                .where(Skill.updated_at >= since)
                .order_by(Skill.updated_at)
            ).all()
            return [
                SkillCard(
                    code=sk.code,
                    name=sk.name,
                    trigger_description=sk.trigger_description,
                    node_path=path,
                    type=sk.type,
                    version=sk.version,
                    score=1.0,
                )
                for sk, path in rows
            ]
