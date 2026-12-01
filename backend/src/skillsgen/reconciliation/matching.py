"""Element matching: candidate (just extracted) vs existing (in a skill).

Scoring is cheap and deterministic; classification (identical, reworded, modified, contradiction, new) is
done by an Adjudicator: `HeuristicAdjudicator` offline, `LLMAdjudicator` for the ambiguous band.
"""

import re
from dataclasses import dataclass, field
from typing import Any, Protocol
from uuid import UUID

from pydantic import BaseModel, Field
from rapidfuzz import fuzz

from skillsgen.llm import LLMClient, cosine, render_template
from skillsgen.methodology import Methodology
from skillsgen.reconciliation.decision import MatchClass

NUMBER_RE = re.compile(r"\d+(?:[.,]\d+)*")
STOPWORDS = {
    "il", "lo", "la", "i", "gli", "le", "un", "una", "di", "da", "del", "della", "dei", "delle", "e", "o",
    "a", "in", "per", "con", "su", "che", "non", "al", "alla", "nel", "nella", "the", "of", "and", "to",
}  # fmt: skip


@dataclass(frozen=True)
class ElementView:
    """What matching needs to know about an element, existing or candidate."""

    section: str
    kind: str
    text: str
    structured: dict[str, Any] | None = None
    documents: frozenset[str] = frozenset()  # document codes of the sources
    embedding: tuple[float, ...] | None = field(default=None, compare=False, hash=False)


@dataclass
class ExistingRef:
    id: UUID
    skill_id: UUID
    view: ElementView
    locked: bool = False
    source_versions: dict[str, str] = field(default_factory=dict)  # document code -> version


def normalize_number(raw: str) -> float | None:
    """'1.000' / '1,000' → 1000; '2,5' → 2.5; '20.000,50' → 20000.5."""
    s = raw
    if "," in s and "." in s:
        s = s.replace(".", "").replace(",", ".") if s.rfind(",") > s.rfind(".") else s.replace(",", "")
    elif re.fullmatch(r"\d{1,3}([.,]\d{3})+", s):
        s = s.replace(".", "").replace(",", "")
    else:
        s = s.replace(",", ".")
    try:
        return float(s)
    except ValueError:
        return None


def numbers(text: str) -> set[float]:
    out = set()
    for raw in NUMBER_RE.findall(text):
        n = normalize_number(raw)
        if n is not None:
            out.add(n)
    return out


def _leaves(cond: Any) -> dict[str, list[Any]]:
    """field -> values used in a structured condition."""
    out: dict[str, list[Any]] = {}
    if not isinstance(cond, dict):
        return out
    for key in ("all", "any"):
        for sub in cond.get(key) or []:
            for f, vs in _leaves(sub).items():
                out.setdefault(f, []).extend(vs)
    if cond.get("not"):
        for f, vs in _leaves(cond["not"]).items():
            out.setdefault(f, []).extend(vs)
    if cond.get("field"):
        out.setdefault(cond["field"], []).append(cond.get("value"))
    return out


def condition_fields(structured: dict[str, Any] | None) -> dict[str, list[Any]]:
    return _leaves((structured or {}).get("condition"))


def _content_tokens(text: str) -> set[str]:
    return {t for t in re.findall(r"[a-zà-ü0-9]+", text.lower()) if t not in STOPWORDS and len(t) > 2}


def score(candidate: ElementView, existing: ElementView, semantic: bool = False) -> float:
    """0-1 similarity: text, boosted when rules test the same facts; small penalty across sections.
    With `semantic`, embedding similarity can raise the score (paraphrases with few shared words)."""
    a, b = candidate.text.lower(), existing.text.lower()
    text_score = max(fuzz.ratio(a, b), fuzz.token_set_ratio(a, b) * 0.95) / 100
    if semantic and candidate.embedding is not None and existing.embedding is not None:
        text_score = max(text_score, cosine(candidate.embedding, existing.embedding) * 0.97)
    fa, fb = condition_fields(candidate.structured), condition_fields(existing.structured)
    if fa and fb:
        overlap = len(set(fa) & set(fb)) / len(set(fa) | set(fb))
        text_score = max(text_score, 0.55 + 0.35 * overlap) if overlap else text_score
    if candidate.section != existing.section:
        text_score -= 0.05
    return round(max(0.0, min(1.0, text_score)), 3)


def best_match(
    candidate: ElementView, pool: list[ExistingRef], exclude: set[UUID], semantic: bool = False
) -> tuple[ExistingRef, float] | None:
    scored = [(e, score(candidate, e.view, semantic)) for e in pool if e.id not in exclude]
    return max(scored, key=lambda x: x[1], default=None)


class Judgement(BaseModel):
    """Adjudicator output (also the LLM structured-output schema)."""

    match_class: MatchClass = Field(alias="class")
    changed_fields: list[str] = Field(default_factory=list)
    confidence: float = Field(default=0.7, ge=0, le=1)
    rationale: str = ""

    model_config = {"populate_by_name": True}


class Adjudicator(Protocol):
    semantic: bool  # whether embedding similarity may bring pairs to this adjudicator

    def judge(self, candidate: ElementView, existing: ExistingRef, similarity: float) -> Judgement: ...


class HeuristicAdjudicator:
    """Deterministic rules. Values (numbers, rule conditions) decide between equivalence and change;
    a change against a *different* document is a contradiction, against the same document a modification."""

    semantic = False  # rules on wording and values: paraphrases are left to a model

    def __init__(self, methodology: Methodology) -> None:
        rec = methodology.reconciliation
        self.identical = float(rec.get("auto_merge_threshold", 0.92))
        self.review = float(rec.get("review_threshold", 0.75))

    def judge(self, candidate: ElementView, existing: ExistingRef, similarity: float) -> Judgement:
        same_doc = bool(candidate.documents & existing.view.documents)
        differs = MatchClass.MODIFIED if same_doc else MatchClass.CONTRADICTION

        fa, fb = condition_fields(candidate.structured), condition_fields(existing.view.structured)
        shared = set(fa) & set(fb)
        if shared:
            changed = sorted(f for f in shared if sorted(map(str, fa[f])) != sorted(map(str, fb[f])))
            if changed:
                return Judgement(
                    match_class=differs,
                    changed_fields=changed,
                    confidence=0.85,
                    rationale=f"Stessa regola, valori diversi per {', '.join(changed)}",
                )

        na, nb = numbers(candidate.text), numbers(existing.view.text)
        if similarity >= self.review and (na - nb) and (nb - na):
            # each side states values the other lacks: a change (same document) or a conflict (other source).
            # A subset is only omitted detail, not a disagreement.
            return Judgement(
                match_class=differs,
                changed_fields=["values"],
                confidence=0.75,
                rationale=f"Testo simile con valori diversi: {sorted(nb)} → {sorted(na)}".replace(".0", ""),
            )
        if similarity >= self.identical:
            return Judgement(
                match_class=MatchClass.IDENTICAL, confidence=similarity, rationale="Stesso contenuto"
            )
        if similarity >= self.review or shared:
            ta, tb = _content_tokens(candidate.text), _content_tokens(existing.view.text)
            extra = ta - tb
            if len(extra) >= max(3, len(tb) // 3):
                return Judgement(
                    match_class=MatchClass.MODIFIED,
                    changed_fields=["text"],
                    confidence=0.7,
                    rationale=f"La nuova fonte aggiunge dettagli ({', '.join(sorted(extra)[:6])})",
                )
            return Judgement(
                match_class=MatchClass.REWORDED, confidence=similarity, rationale="Stesso significato"
            )
        return Judgement(
            match_class=MatchClass.NEW, confidence=1 - similarity, rationale="Nessun elemento equivalente"
        )


class LLMAdjudicator:
    """Model judgement for the ambiguous band; clear cases are left to the heuristic (cost control)."""

    semantic = True

    def __init__(self, llm: LLMClient, methodology: Methodology) -> None:
        self.llm = llm
        self.m = methodology
        self.fallback = HeuristicAdjudicator(methodology)

    def judge(self, candidate: ElementView, existing: ExistingRef, similarity: float) -> Judgement:
        quick = self.fallback.judge(candidate, existing, similarity)
        if similarity >= self.fallback.identical and quick.match_class is MatchClass.IDENTICAL:
            return quick
        if similarity < self.fallback.review - 0.15 and quick.match_class is MatchClass.NEW:
            return quick
        prompt = render_template(
            self.m.prompt("adjudicate_match"),
            candidate=f"[{candidate.section}/{candidate.kind}] {candidate.text} {candidate.structured or ''}",
            candidate_source=", ".join(sorted(candidate.documents)),
            existing=f"[{existing.view.section}/{existing.view.kind}] {existing.view.text} "
            f"{existing.view.structured or ''}",
            existing_sources=", ".join(f"{d} v{v}" for d, v in existing.source_versions.items())
            or "inserito a mano",
            locked="sì" if existing.locked else "no",
        )
        return self.llm.structured(prompt, Judgement, model=self.m.models["adjudication"], max_tokens=800)
