"""Decisions that shape the taxonomy above the skills: which level-1 domain a process belongs to, and how its
activity skills group into sub-processes. Backed by an LLM (prompts classify_process, group_subprocesses) or
by a heuristic when no model is configured (golden extractions, tests)."""

import logging
import re
import unicodedata
from typing import Protocol
from uuid import UUID

from pydantic import BaseModel, Field

from skillsgen.llm import LLMClient, render_template
from skillsgen.methodology import Methodology

log = logging.getLogger(__name__)


class Domain(BaseModel):
    id: UUID
    code: str
    name: str
    description: str = ""


class ExistingSubprocess(BaseModel):
    id: UUID
    code: str
    name: str
    skill_titles: list[str] = Field(default_factory=list)


class SkillSummary(BaseModel):
    title: str
    trigger: str = ""


class DomainChoice(BaseModel):
    """LLM structured output of classify_process."""

    domain_code: str
    confidence: float = Field(ge=0, le=1)
    rationale: str
    process_name: str = ""


class PlannedGroup(BaseModel):
    name: str = ""
    description: str = ""
    existing_code: str | None = Field(default=None, description="Code of an existing sub-process to reuse")
    skills: list[int] = Field(description="Numbers of the skills in the group, as listed")


class SubprocessPlan(BaseModel):
    """LLM structured output of group_subprocesses."""

    groups: list[PlannedGroup] = Field(default_factory=list)


class TaxonomyPlanner(Protocol):
    def classify(
        self, process: str, document_code: str, activities: list[str], domains: list[Domain]
    ) -> DomainChoice: ...

    def group(
        self, process: str, skills: list[SkillSummary], existing: list[ExistingSubprocess]
    ) -> SubprocessPlan: ...


def _words(text: str) -> set[str]:
    folded = unicodedata.normalize("NFKD", text.lower()).encode("ascii", "ignore").decode()
    return {w[:6] for w in re.findall(r"[a-z]{4,}", folded)}


class HeuristicPlanner:
    """No model: domain by word overlap with the domain descriptions (low confidence, so a human checks
    it in the review); no sub-processes (the process stays flat)."""

    def classify(
        self, process: str, document_code: str, activities: list[str], domains: list[Domain]
    ) -> DomainChoice:
        words = _words(" ".join([process, *activities]))
        best = max(domains, key=lambda d: len(words & _words(f"{d.name} {d.description}")))
        return DomainChoice(
            domain_code=best.code,
            confidence=0.3,
            rationale="Scelta automatica senza modello linguistico: verificare il dominio.",
        )

    def group(
        self, process: str, skills: list[SkillSummary], existing: list[ExistingSubprocess]
    ) -> SubprocessPlan:
        return SubprocessPlan()


class LLMPlanner:
    def __init__(self, client: LLMClient, methodology: Methodology) -> None:
        self.client = client
        self.m = methodology

    def classify(
        self, process: str, document_code: str, activities: list[str], domains: list[Domain]
    ) -> DomainChoice:
        prompt = render_template(
            self.m.prompt("classify_process"),
            domains="\n".join(f"- {d.code}: {d.name}. {d.description}" for d in domains),
            process=process,
            document_code=document_code,
            activities="\n".join(f"- {a}" for a in activities[:60]),
        )
        try:
            return self.client.structured(
                prompt, DomainChoice, model=self.m.models["taxonomy"], max_tokens=1500
            )
        except Exception:  # placing the process must not lose the document: fall back on word overlap
            log.warning("classify_process failed, heuristic domain used", exc_info=True)
            return HeuristicPlanner().classify(process, document_code, activities, domains)

    def group(
        self, process: str, skills: list[SkillSummary], existing: list[ExistingSubprocess]
    ) -> SubprocessPlan:
        prompt = render_template(
            self.m.prompt("group_subprocesses"),
            process=process,
            skills="\n".join(f"{i}. {s.title} — {s.trigger}" for i, s in enumerate(skills, start=1)),
            existing="\n".join(f"- {e.code}: {e.name} → {', '.join(e.skill_titles)}" for e in existing)
            or "(nessuno)",
            max_children=self.m.taxonomy.get("max_children", 9),
            output_language=self.m.extraction.get("output_language", "italiano"),
        )
        try:
            return self.client.structured(
                prompt, SubprocessPlan, model=self.m.models["taxonomy"], max_tokens=4000
            )
        except Exception:  # without a plan the activities stay directly under the process
            log.warning("group_subprocesses failed, no sub-processes proposed", exc_info=True)
            return SubprocessPlan(groups=[])
