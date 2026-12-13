"""Compare Anthropic's skill authoring guide with the methodology, when a user asks for it.

Nothing runs on a schedule and nothing is changed: the result is a list of proposed changes to the
methodology, which follow the usual path (a new methodology version, approved by the user).
"""

import hashlib
import re
from collections.abc import Callable
from uuid import UUID

import httpx
import yaml
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from skillsgen.domain.models import BestPracticeReview
from skillsgen.llm import LLMClient
from skillsgen.llm.templates import render_template
from skillsgen.methodology import Methodology

Fetcher = Callable[[str], str]
MAX_GUIDE_CHARS = 60_000


class BestPracticeProposal(BaseModel):
    topic: str
    guide_says: str
    app_does: str
    change: str
    where: str


class BestPracticeReport(BaseModel):
    """LLM structured output."""

    summary: str
    proposals: list[BestPracticeProposal] = Field(default_factory=list)


class BestPracticeResult(BaseModel):
    checked_at: str
    source_url: str
    methodology_version: str
    changed: bool  # the guide differs from the previous check (always true the first time)
    first_check: bool
    analysed: bool  # False when no language model is configured: only the change is reported
    summary: str = ""
    proposals: list[BestPracticeProposal] = Field(default_factory=list)


def fetch_guide(url: str) -> str:
    """The guide as markdown (the docs serve it with a .md suffix), or the page text as a fallback."""
    with httpx.Client(timeout=30, follow_redirects=True) as http:
        md = http.get(url.rstrip("/") + ".md")
        if md.status_code == 200 and "<html" not in md.text[:500].lower():
            return md.text
        page = http.get(url)
        page.raise_for_status()
    text = re.sub(r"(?is)<(script|style)[^>]*>.*?</\1>", " ", page.text)
    text = re.sub(r"(?s)<[^>]+>", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def _hash(text: str) -> str:
    return hashlib.sha256(re.sub(r"\s+", " ", text).strip().encode()).hexdigest()


def latest_review(session: Session) -> BestPracticeResult | None:
    row = session.scalar(select(BestPracticeReview).order_by(BestPracticeReview.created_at.desc()).limit(1))
    return BestPracticeResult.model_validate(row.result) if row else None


def check_best_practices(
    session: Session,
    tenant_id: UUID,
    m: Methodology,
    client: LLMClient | None,
    user: str,
    fetch: Fetcher = fetch_guide,
) -> BestPracticeResult:
    url = str(m.best_practices.get("source_url", ""))
    if not url:
        raise ValueError("La metodologia non indica l'indirizzo della guida (best_practices.source_url)")
    guide = fetch(url)
    digest = _hash(guide)
    previous = session.scalar(
        select(BestPracticeReview).order_by(BestPracticeReview.created_at.desc()).limit(1)
    )
    changed = previous is None or previous.content_hash != digest
    report = BestPracticeReport(summary="")
    if client is not None:
        note = ""
        if previous is not None and not changed:
            note = "\nLa guida non è cambiata dall'ultima verifica: concentrati su ciò che manca ancora."
        prompt = render_template(
            m.prompt("review_best_practices"),
            output_language=m.extraction.get("output_language", "italiano"),
            previous=note,
            guide=guide[:MAX_GUIDE_CHARS],
            methodology_version=m.version,
            best_practices=yaml.safe_dump(m.best_practices, allow_unicode=True, sort_keys=False),
            sections=", ".join(f"{s.id.value} ({s.heading})" for s in m.skill.sections),
            write_trigger=m.prompt("write_trigger"),
        )
        report = client.structured(prompt, BestPracticeReport, model=m.models["taxonomy"], max_tokens=8000)
    row = BestPracticeReview(
        tenant_id=tenant_id,
        source_url=url,
        content_hash=digest,
        methodology_version=m.version,
        changed=changed,
        requested_by=user,
        result={},
    )
    session.add(row)
    session.flush()
    result = BestPracticeResult(
        checked_at=row.created_at.isoformat() if row.created_at else "",
        source_url=url,
        methodology_version=m.version,
        changed=changed,
        first_check=previous is None,
        analysed=client is not None,
        summary=report.summary,
        proposals=report.proposals,
    )
    row.result = result.model_dump(mode="json")
    return result
