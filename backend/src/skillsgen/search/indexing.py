"""Embedding index maintenance: fill missing vectors for skills and elements (apply clears stale ones)."""

from functools import lru_cache

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from skillsgen.core.config import get_settings
from skillsgen.domain.models import ElementStatus, Skill, SkillElement
from skillsgen.llm import Embedder, build_embedder


@lru_cache
def configured_embedder() -> Embedder | None:
    s = get_settings()
    return build_embedder(
        s.embedding_provider, model=s.embedding_model, dim=s.embedding_dim, api_key=s.embedding_api_key
    )


def skill_index_text(skill: Skill) -> str:
    """What an agent request should be close to: the activity, when to use it, example requests."""
    tests = " ".join(str(t) for t in (skill.trigger_tests or []))
    return f"{skill.title}. {skill.trigger_description} {tests}".strip()


def refresh_embeddings(
    session: Session, embedder: Embedder, *, rebuild: bool = False, batch: int = 64
) -> tuple[int, int]:
    """Embed skills and active elements without a vector (all of them with `rebuild`)."""
    if rebuild:
        session.execute(update(Skill).values(embedding=None))
        session.execute(update(SkillElement).values(embedding=None))
    skills = session.scalars(select(Skill).where(Skill.embedding.is_(None))).all()
    for i in range(0, len(skills), batch):
        part = skills[i : i + batch]
        for skill, vec in zip(part, embedder.embed([skill_index_text(s) for s in part]), strict=True):
            skill.embedding = vec
    elements = session.scalars(
        select(SkillElement).where(
            SkillElement.embedding.is_(None), SkillElement.status == ElementStatus.ACTIVE
        )
    ).all()
    for i in range(0, len(elements), batch):
        epart = elements[i : i + batch]
        for element, vec in zip(epart, embedder.embed([e.text for e in epart]), strict=True):
            element.embedding = vec
    session.flush()
    return len(skills), len(elements)


def refresh_if_configured(session: Session) -> None:
    embedder = configured_embedder()
    if embedder is not None:
        refresh_embeddings(session, embedder)
