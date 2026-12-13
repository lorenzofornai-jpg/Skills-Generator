"""Compose skill drafts from extracted elements.

1. Group elements by activity (fuzzy match of activity names).
2. One skill per activity; element keys per section (S1, R1, ...); duplicates merged with their sources.
3. Process-level elements go to a composite skill that also orchestrates the activity skills.
4. Skill type from content; granularity warnings from the methodology.
"""

import logging
import re
import unicodedata
from collections import Counter
from collections.abc import Callable

from pydantic import BaseModel, Field
from rapidfuzz import fuzz

from skillsgen.domain.models import Section, SkillStatus, SkillType
from skillsgen.domain.schemas import Element, ExtractedElement, NodeRef, SkillDocument, SourceRef
from skillsgen.extraction import ExtractedChunk
from skillsgen.ingestion import DocumentIdentity
from skillsgen.llm import LLMClient, render_template
from skillsgen.methodology import Methodology

SECTION_PREFIX = {
    Section.SCOPE: "SC",
    Section.PREREQUISITES: "P",
    Section.PROCEDURE: "S",
    Section.RULES: "R",
    Section.OUTPUTS: "O",
    Section.EXCEPTIONS: "E",
    Section.CONTROLS: "C",
    Section.RELATED: "L",
    Section.RESOURCES: "X",
    Section.GLOSSARY: "G",
    Section.SUPERSEDED: "SR",
}
PROCEDURAL_KINDS = {"step", "decision"}
DECISIONAL_KINDS = {"rule", "threshold", "control"}


class DraftSource(BaseModel):
    document_code: str
    version: str
    locator: str


class DraftElement(BaseModel):
    key: str
    section: Section
    kind: str
    text: str
    structured: dict[str, object] | None = None
    confidence: float
    actors: list[str] = Field(default_factory=list)
    systems: list[str] = Field(default_factory=list)
    business_objects: list[str] = Field(default_factory=list)
    sources: list[DraftSource] = Field(default_factory=list)


class SkillMeta(BaseModel):
    """LLM structured output of the write_trigger prompt."""

    title: str
    trigger_description: str
    trigger_tests: list[str] = Field(default_factory=list)


class SkillDraft(BaseModel):
    ref: str  # temporary reference inside a changeset, e.g. "skill:3"
    activity: str
    name: str  # slug
    title: str
    type: SkillType
    trigger_description: str
    trigger_tests: list[str] = Field(default_factory=list)
    confidence: float
    elements: list[DraftElement]
    invokes: list[str] = Field(default_factory=list)  # composite: ordered refs of activity skills
    warnings: list[str] = Field(default_factory=list)


class Composition(BaseModel):
    process_title: str
    document_code: str
    skills: list[SkillDraft]

    @property
    def composite(self) -> SkillDraft | None:
        return next((s for s in self.skills if s.type is SkillType.COMPOSITE), None)


MetaWriter = Callable[[str, str, list[DraftElement]], SkillMeta]


def slugify(text: str) -> str:
    ascii_text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "-", ascii_text.lower()).strip("-")[:64]


def activity_similarity(a: str, b: str) -> float:
    """0-100. Activities are verb + object: a different verb is a different activity
    ("Creare richiesta" vs "Approvare richiesta"), so the verb stem must match."""
    a, b = a.strip().lower(), b.strip().lower()
    verb_a, verb_b = a.split(" ", 1)[0], b.split(" ", 1)[0]
    if verb_a[:5] != verb_b[:5]:
        return 0.0
    return float(fuzz.token_sort_ratio(a, b))


def _cluster_activities(names: list[str], threshold: int) -> dict[str, str]:
    """Map every activity name to the canonical name of its cluster (first seen wins as anchor)."""
    canon: dict[str, str] = {}
    anchors: list[str] = []
    for name in names:
        key = name.strip().lower()
        if key in canon:
            continue
        best = max(anchors, key=lambda a: activity_similarity(key, a), default=None)
        if best is not None and activity_similarity(key, best) >= threshold:
            canon[key] = canon[best]
        else:
            anchors.append(key)
            canon[key] = name.strip()
    return canon


def _skill_type(elements: list[DraftElement]) -> SkillType:
    kinds = {e.kind for e in elements if e.section is not Section.SUPERSEDED}
    if kinds & PROCEDURAL_KINDS:
        return SkillType.PROCEDURAL
    if kinds & DECISIONAL_KINDS:
        return SkillType.DECISIONAL
    return SkillType.REFERENCE


def _to_draft_elements(
    items: list[tuple[ExtractedElement, DraftSource]], start_counters: Counter[Section] | None = None
) -> list[DraftElement]:
    counters: Counter[Section] = start_counters or Counter()
    result: list[DraftElement] = []
    for el, src in items:
        dup = next(
            (
                d
                for d in result
                if d.section == el.section and fuzz.ratio(d.text.lower(), el.text.lower()) >= 95
            ),
            None,
        )
        if dup is not None:
            if src not in dup.sources:
                dup.sources.append(src)
            continue
        counters[el.section] += 1
        structured = el.structured.model_dump(by_alias=True, exclude_none=True) if el.structured else None
        result.append(
            DraftElement(
                key=f"{SECTION_PREFIX[el.section]}{counters[el.section]}",
                section=el.section,
                kind=el.kind,
                text=el.text.strip(),
                structured=structured,
                confidence=el.confidence,
                actors=el.actors,
                systems=el.systems,
                business_objects=el.business_objects,
                sources=[src],
            )
        )
    return result


def _warnings(elements: list[DraftElement], m: Methodology) -> list[str]:
    g = m.skill.granularity
    steps = sum(1 for e in elements if e.section is Section.PROCEDURE)
    warnings = []
    if steps > g.get("split_if_steps_over", 15):
        warnings.append(f"{steps} passi: valutare la divisione in sotto-skill")
    if 0 < steps < g.get("merge_if_steps_under", 3) and not any(e.section is Section.RULES for e in elements):
        warnings.append(f"solo {steps} passi: valutare l'accorpamento nella skill padre")
    actors = {a.lower() for e in elements if e.section is Section.PROCEDURE for a in e.actors}
    if len(actors) - 1 > g.get("split_if_role_handoffs_over", 3):
        warnings.append(f"{len(actors)} ruoli nella procedura: valutare la divisione")
    return warnings


log = logging.getLogger(__name__)

PROCESS_ACTIVITY = "__process__"  # activity name passed to meta writers for the composite skill


def default_meta_for(methodology: Methodology) -> MetaWriter:
    """Title and description without a language model, from the methodology's templates (third person,
    what the skill does and when to use it, as the skill authoring best practices ask)."""
    bp = methodology.best_practices

    def write(activity: str, process: str, elements: list[DraftElement]) -> SkillMeta:
        if activity == PROCESS_ACTIVITY:
            template = bp.get("default_trigger_process", "{process}")
            return SkillMeta(title=process, trigger_description=template.format(process=process).strip())
        template = bp.get("default_trigger_activity", "{activity} ({process})")
        lower = activity[:1].lower() + activity[1:]
        text = template.format(activity=activity, activity_lower=lower, process=process)
        return SkillMeta(title=activity, trigger_description=text.strip())

    return write


def _default_meta(activity: str, process: str, elements: list[DraftElement]) -> SkillMeta:
    """Fallback when no methodology is at hand (tests, dry runs)."""
    if activity == PROCESS_ACTIVITY:
        return SkillMeta(
            title=process,
            trigger_description=f"Dà la visione d'insieme del processo {process}: fasi, skill da eseguire, "
            "regole trasversali, ruoli e glossario. Da usare per orientarsi nel processo.",
        )
    return SkillMeta(
        title=activity,
        trigger_description=f"Guida l'attività «{activity}» del processo {process}. Da usare quando si deve "
        f"{activity[:1].lower()}{activity[1:]}.",
    )


def compose_skills(
    identity: DocumentIdentity,
    extracted: list[ExtractedChunk],
    methodology: Methodology,
    meta_writer: MetaWriter | None = None,
) -> Composition:
    write_meta = meta_writer or default_meta_for(methodology)
    threshold = int(methodology.composition.get("activity_merge_threshold", 88))
    process = identity.title

    flat: list[tuple[ExtractedElement, DraftSource]] = []
    for ec in extracted:
        src = DraftSource(document_code=identity.code, version=identity.version, locator=ec.chunk.locator)
        flat += [(el, src) for el in ec.extraction.elements]

    canon = _cluster_activities([el.activity for el, _ in flat if el.scope == "activity"], threshold)
    groups: dict[str, list[tuple[ExtractedElement, DraftSource]]] = {}
    process_items: list[tuple[ExtractedElement, DraftSource]] = []
    for el, src in flat:
        if el.scope == "process":
            process_items.append((el, src))
        else:
            groups.setdefault(canon[el.activity.strip().lower()], []).append((el, src))

    if methodology.composition.get("consolidate_fragmented_activities", False):
        groups = _consolidate_fragments(
            groups,
            int(methodology.composition.get("fragment_max_steps", 2)),
            int(methodology.composition.get("fragment_min_count", 3)),
        )

    handoff_verbs = [str(v).lower() for v in methodology.composition.get("handoff_verbs", [])]
    if handoff_verbs:
        groups = _fold_handoffs(
            groups, handoff_verbs, int(methodology.composition.get("fragment_max_steps", 2))
        )

    if methodology.composition.get("fold_scope_only_activities", False):
        for activity in [a for a, items in groups.items() if _is_general_part(items)]:
            process_items += groups.pop(activity)

    skills: list[SkillDraft] = []
    for i, (activity, items) in enumerate(groups.items(), start=1):
        elements = _to_draft_elements(items)
        meta = write_meta(activity, process, elements)
        skills.append(
            SkillDraft(
                ref=f"skill:{i}",
                activity=activity,
                name=slugify(meta.title),
                title=meta.title,
                type=_skill_type(elements),
                trigger_description=meta.trigger_description,
                trigger_tests=meta.trigger_tests,
                confidence=round(sum(e.confidence for e in elements) / len(elements), 2),
                elements=elements,
                warnings=_warnings(elements, methodology),
            )
        )

    if skills or process_items:
        skills.append(_composite(identity, skills, process_items, write_meta))
    return Composition(process_title=process, document_code=identity.code, skills=skills)


def _steps(items: list[tuple[ExtractedElement, DraftSource]]) -> int:
    return sum(1 for el, _ in items if el.kind in ("step", "decision"))


def _actors(items: list[tuple[ExtractedElement, DraftSource]]) -> set[str]:
    return {actor.strip().lower() for el, _ in items for actor in el.actors if actor.strip()}


def _steps_in(items: list[tuple[ExtractedElement, DraftSource]], locator: str) -> int:
    return _steps([(el, src) for el, src in items if src.locator == locator])


def _consolidate_fragments(
    groups: dict[str, list[tuple[ExtractedElement, DraftSource]]], max_steps: int, min_count: int
) -> dict[str, list[tuple[ExtractedElement, DraftSource]]]:
    """A model may name every step of a numbered list as its own activity. When a chunk holds at least
    `min_count` such fragments (activities found only in that chunk, with at most `max_steps` steps), they
    join the activity of that chunk with the most steps (the first one on a tie). One or two small
    activities next to a larger one are legitimate (e.g. "change a purchase order") and stay apart, and so
    does a fragment performed by roles the host does not involve: a hand-off is an activity boundary."""

    def home(items: list[tuple[ExtractedElement, DraftSource]]) -> str | None:
        locators = {src.locator for _, src in items}
        return locators.pop() if len(locators) == 1 else None

    by_chunk: dict[str, list[str]] = {}
    for activity, items in groups.items():
        for loc in dict.fromkeys(src.locator for _, src in items):
            by_chunk.setdefault(loc, []).append(activity)
    merged = {a: list(items) for a, items in groups.items()}
    for loc, activities in by_chunk.items():
        fragments = [a for a in activities if home(groups[a]) == loc and _steps(groups[a]) <= max_steps]
        if len(activities) < 2 or len(fragments) < min_count:
            continue

        host = max(activities, key=lambda a: (_steps_in(groups[a], loc), -activities.index(a)))
        host_actors = _actors(groups[host])
        for a in fragments:
            other_roles = _actors(groups[a]) - host_actors
            if a != host and a in merged and host in merged and not other_roles:
                merged[host] += merged.pop(a)
    return merged


def _fold_handoffs(
    groups: dict[str, list[tuple[ExtractedElement, DraftSource]]], verbs: list[str], max_steps: int
) -> dict[str, list[tuple[ExtractedElement, DraftSource]]]:
    """A notice that closes a role's work ("Avvisare il Quality Engineer", "Inoltrare la segnalazione") is
    the last step of that role's activity, not an activity of its own: a small activity named with a
    hand-off verb joins the activity right before it when the same roles perform both. A hand-off with no
    such predecessor (the first one of a process, or one sent by a different role) stays."""
    merged: dict[str, list[tuple[ExtractedElement, DraftSource]]] = {}
    previous: str | None = None
    for activity, items in groups.items():
        first_word = activity.strip().split(" ", 1)[0].lower()
        actors = _actors(items)
        if (
            previous is not None
            and first_word in verbs
            and _steps(items) <= max_steps
            and actors
            and actors <= _actors(merged[previous])
        ):
            merged[previous] += items
            continue
        merged[activity] = list(items)
        previous = activity
    return merged


def _is_general_part(items: list[tuple[ExtractedElement, DraftSource]]) -> bool:
    """Scope/definitions without any step or decision: the document's general part, not an activity."""
    sections = {el.section for el, _ in items}
    return Section.SCOPE in sections and Section.PROCEDURE not in sections


def _locator_key(locator: str) -> tuple[int, ...]:
    nums = re.findall(r"\d+", locator.split("/")[0])
    return tuple(int(n) for n in nums) or (10_000,)


def _flow_position(skill: SkillDraft) -> tuple[int, ...]:
    """Document position of the activity: first procedure element, else first rule, else first element."""
    for sections in ({Section.PROCEDURE}, {Section.RULES}, set(Section)):
        locs = [src.locator for e in skill.elements if e.section in sections for src in e.sources]
        if locs:
            return min(_locator_key(loc) for loc in locs)
    return (10_000,)


def _composite(
    identity: DocumentIdentity,
    activity_skills: list[SkillDraft],
    process_items: list[tuple[ExtractedElement, DraftSource]],
    write_meta: MetaWriter,
) -> SkillDraft:
    elements = _to_draft_elements(process_items)
    counters: Counter[Section] = Counter(e.section for e in elements)
    ordered = sorted((s for s in activity_skills if s.type is not SkillType.REFERENCE), key=_flow_position)
    for s in ordered:
        counters[Section.PROCEDURE] += 1
        elements.append(
            DraftElement(
                key=f"S{counters[Section.PROCEDURE]}",
                section=Section.PROCEDURE,
                kind="step",
                text=f"Eseguire la skill «{s.title}»",
                structured={"invoke_skill": s.ref},
                confidence=1.0,
            )
        )
    title = identity.title
    meta = write_meta(PROCESS_ACTIVITY, title, elements)
    return SkillDraft(
        ref="skill:0",
        activity=title,
        name=slugify(title),
        title=title,
        type=SkillType.COMPOSITE,
        trigger_description=meta.trigger_description,
        trigger_tests=meta.trigger_tests,
        confidence=1.0,
        elements=elements,
        invokes=[s.ref for s in ordered],
    )


def mapping_meta_writer(metadata: dict[str, dict[str, object]]) -> MetaWriter:
    """Meta writer replaying stored metadata by activity (golden sets); default text when missing."""

    def write(activity: str, process: str, elements: list[DraftElement]) -> SkillMeta:
        stored = metadata.get(activity.strip().lower())
        if stored is None:
            return _default_meta(activity, process, elements)
        default = _default_meta(activity, process, elements)
        return SkillMeta.model_validate({"title": default.title, **stored})

    return write


def llm_meta_writer(client: LLMClient, methodology: Methodology) -> MetaWriter:
    """Meta writer backed by an LLMClient and the write_trigger prompt."""

    def write(activity: str, process: str, elements: list[DraftElement]) -> SkillMeta:
        prompt = render_template(
            methodology.prompt("write_trigger"),
            output_language=methodology.extraction.get("output_language", "italiano"),
            activity=activity,
            process=process,
            elements="\n".join(f"- [{e.section.value}] {e.text}" for e in elements[:40]),
        )
        try:
            return client.structured(prompt, SkillMeta, model=methodology.models["naming"], max_tokens=2000)
        except Exception:  # naming is cosmetic: a failed call must not lose the whole document
            log.warning("write_trigger failed for %r, default meta used", activity, exc_info=True)
            return default_meta_for(methodology)(activity, process, elements)

    return write


__all__ = [
    "PROCESS_ACTIVITY",
    "SECTION_PREFIX",
    "Composition",
    "DraftElement",
    "DraftSource",
    "SkillDraft",
    "SkillMeta",
    "activity_similarity",
    "compose_skills",
    "default_meta_for",
    "draft_document",
    "llm_meta_writer",
    "mapping_meta_writer",
    "slugify",
]


def draft_document(draft: SkillDraft, methodology_version: str, node_name: str = "") -> SkillDocument:
    """SkillDocument view of a draft (dry runs and review previews: no codes assigned yet)."""
    return SkillDocument(
        code=draft.ref,
        name=draft.name,
        title=draft.title,
        type=draft.type,
        status=SkillStatus.DRAFT,
        version="0.0.0",
        trigger_description=draft.trigger_description,
        confidence=draft.confidence,
        primary_node=NodeRef(code="", name=node_name, path=""),
        methodology_version=methodology_version,
        elements=[
            Element(
                key=e.key,
                section=e.section,
                kind=e.kind,
                text=e.text,
                structured=e.structured,
                confidence=e.confidence,
                sources=[SourceRef(**s.model_dump()) for s in e.sources],
            )
            for e in draft.elements
        ],
    )
