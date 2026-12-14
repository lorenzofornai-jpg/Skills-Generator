"""Taxonomy proposal for one document (methodology 1.4.0).

    level 1  domain       defined by the user (Core / Support / Governance...), never created here
    level 2  process      one per document; placed under a domain by the planner, reused when it exists
    level 3+ sub-process  proposed by the planner when the process has many activity skills; each one gets
                          a composite skill that orchestrates its activities

Skills hang from the deepest node that contains them: a sub-process, or the process itself for an activity
that fits no group. Branches therefore close at different levels. Everything is a proposal: nodes and links
go through the review like any other operation.
"""

import re
from uuid import UUID

from pydantic import BaseModel, Field
from rapidfuzz import fuzz

from skillsgen.domain.models import Section, SkillType
from skillsgen.methodology import Methodology
from skillsgen.skills import Composition, DraftElement, SkillDraft, slugify
from skillsgen.skills.composer import PROCESS_ACTIVITY, MetaWriter, _flow_position, default_meta_for
from skillsgen.taxonomy.planner import (
    Domain,
    ExistingSubprocess,
    HeuristicPlanner,
    SkillSummary,
    SubprocessPlan,
    TaxonomyPlanner,
)


class NodeDraft(BaseModel):
    ref: str
    name: str
    kind: str = "process"  # process | subprocess (domains are created only by users)
    parent_ref: str | None = None
    parent_id: UUID | None = None  # an existing parent (domain or process)
    existing_id: UUID | None = None  # the node already exists: nothing to create
    description: str = ""
    confidence: float = 1.0
    rationale: str = "Nodo proposto dalla struttura del documento"


class TaxonomyProposal(BaseModel):
    nodes: list[NodeDraft]
    skill_node: dict[str, str]  # skill ref -> node ref (primary link)
    notes: list[str] = Field(default_factory=list)


class ExistingProcess(BaseModel):
    id: UUID
    code: str
    name: str
    domain_id: UUID | None = None
    subprocesses: list[ExistingSubprocess] = Field(default_factory=list)


class ExistingTaxonomy(BaseModel):
    domains: list[Domain] = Field(default_factory=list)
    processes: list[ExistingProcess] = Field(default_factory=list)


PROCESS_REF = "node:0"


def _match_process(title: str, processes: list[ExistingProcess], threshold: int) -> ExistingProcess | None:
    scored = [(fuzz.token_set_ratio(title.lower(), p.name.lower()), p) for p in processes]
    best = max(scored, key=lambda item: item[0], default=(0, None))
    return best[1] if best[0] >= threshold else None


def clean_process_name(title: str, document_code: str) -> str:
    """Fallback business name from a document title: no document code, version or underscores."""
    name = title.replace("_", " ")
    if document_code:
        name = re.sub(re.escape(document_code), " ", name, flags=re.IGNORECASE)
    name = re.sub(r"\b(rev|v)\.?\s*\d+(\.\d+)*\b", " ", name, flags=re.IGNORECASE)
    name = re.sub(r"\s+", " ", name).strip(" -–—:·")
    return name or title


def _process_node(
    composition: Composition,
    existing: ExistingTaxonomy,
    planner: TaxonomyPlanner,
    threshold: int,
) -> tuple[NodeDraft, ExistingProcess | None, list[str]]:
    notes: list[str] = []
    hit = _match_process(composition.process_title, existing.processes, threshold)
    if hit is not None:
        node = NodeDraft(ref=PROCESS_REF, name=hit.name, existing_id=hit.id)
        return node, hit, notes
    node = NodeDraft(
        ref=PROCESS_REF,
        name=clean_process_name(composition.process_title, composition.document_code),
        description=f"Processo descritto in {composition.document_code}.",
    )
    if not existing.domains:
        notes.append(
            "Nessun dominio di livello 1 definito: il processo è stato creato alla radice. "
            "Definisci i domini nella pagina Tassonomia."
        )
        return node, None, notes
    activities = [s.title for s in composition.skills if s.type is not SkillType.COMPOSITE]
    choice = planner.classify(
        composition.process_title, composition.document_code, activities, existing.domains
    )
    domain = next((d for d in existing.domains if d.code == choice.domain_code), None)
    if domain is None:  # the model answered outside the list: fall back on the heuristic
        choice = HeuristicPlanner().classify(
            composition.process_title, composition.document_code, activities, existing.domains
        )
        domain = next(d for d in existing.domains if d.code == choice.domain_code)
    if choice.process_name.strip():
        node.name = choice.process_name.strip()
        # another document may describe the same process under a different title
        hit = _match_process(node.name, existing.processes, threshold)
        if hit is not None:
            return NodeDraft(ref=PROCESS_REF, name=hit.name, existing_id=hit.id), hit, notes
    node.parent_id = domain.id
    node.confidence = choice.confidence
    node.rationale = f"Dominio «{domain.name}»: {choice.rationale}"
    return node, None, notes


def _valid_groups(
    plan: SubprocessPlan, count: int, existing_codes: set[str], max_children: int
) -> SubprocessPlan:
    """Drop invalid numbers, repeated skills, groups of one and oversized groups."""
    seen: set[int] = set()
    groups = []
    for g in plan.groups:
        members = [i for i in dict.fromkeys(g.skills) if 1 <= i <= count and i not in seen]
        existing_code = g.existing_code if g.existing_code in existing_codes else None
        if (len(members) < 2 and existing_code is None) or len(members) > max_children or not members:
            continue
        if existing_code is None and not g.name.strip():
            continue
        seen.update(members)
        groups.append(g.model_copy(update={"skills": members, "existing_code": existing_code}))
    return SubprocessPlan(groups=groups)


def _group_rationale(description: str, members: list[SkillDraft]) -> str:
    titles = "; ".join(s.title for s in members)
    head = description.strip().rstrip(".")
    return f"{head}. Attività: {titles}." if head else f"Attività: {titles}."


def _name_process_composite(composition: Composition, name: str) -> Composition:
    """The process composite takes the business name of the process, not the document title."""
    if not name.strip():
        return composition
    skills = [
        s.model_copy(update={"title": name, "name": slugify(name), "activity": name})
        if s.ref == "skill:0" and s.type is SkillType.COMPOSITE
        else s
        for s in composition.skills
    ]
    return composition.model_copy(update={"skills": skills})


def _invoke(key: str, skill: SkillDraft) -> DraftElement:
    return DraftElement(
        key=key,
        section=Section.PROCEDURE,
        kind="step",
        text=f"Eseguire la skill «{skill.title}»",
        structured={"invoke_skill": skill.ref},
        confidence=1.0,
    )


def _subprocess_composite(
    ref: str, name: str, members: list[SkillDraft], write_meta: MetaWriter
) -> SkillDraft:
    ordered = sorted(members, key=_flow_position)
    elements = [_invoke(f"S{i}", s) for i, s in enumerate(ordered, start=1)]
    meta = write_meta(PROCESS_ACTIVITY, name, elements)
    return SkillDraft(
        ref=ref,
        activity=name,
        name=slugify(name),
        title=name,
        type=SkillType.COMPOSITE,
        trigger_description=meta.trigger_description,
        trigger_tests=meta.trigger_tests,
        confidence=1.0,
        elements=elements,
        invokes=[s.ref for s in ordered],
    )


def _rewire_process_composite(process: SkillDraft, replaced: dict[str, SkillDraft]) -> SkillDraft:
    """In the process composite, the invocations of grouped skills become one invocation of their
    sub-process, at the position of its first member."""
    kept: list[DraftElement] = []
    invoked: set[str] = set()
    for el in process.elements:
        target = (el.structured or {}).get("invoke_skill") if el.section is Section.PROCEDURE else None
        if isinstance(target, str) and target in replaced:
            group = replaced[target]
            if group.ref not in invoked:
                invoked.add(group.ref)
                kept.append(_invoke("", group))
            continue
        kept.append(el)
    n = 0
    for el in kept:  # renumber the procedure keys (S1, S2...)
        if el.section is Section.PROCEDURE:
            n += 1
            el.key = f"S{n}"
    invokes = [
        str((e.structured or {})["invoke_skill"]) for e in kept if (e.structured or {}).get("invoke_skill")
    ]
    return process.model_copy(update={"elements": kept, "invokes": invokes})


def propose_taxonomy(
    composition: Composition,
    methodology: Methodology,
    existing: ExistingTaxonomy | None = None,
    planner: TaxonomyPlanner | None = None,
    write_meta: MetaWriter | None = None,
) -> tuple[Composition, TaxonomyProposal]:
    existing = existing or ExistingTaxonomy()
    planner = planner or HeuristicPlanner()
    write_meta = write_meta or default_meta_for(methodology)
    threshold = int(methodology.composition.get("activity_merge_threshold", 88))
    if not composition.skills:  # nothing extracted: no process to place (and no model call to make)
        return composition, TaxonomyProposal(
            nodes=[],
            skill_node={},
            notes=[
                "Nessun elemento estratto da questo caricamento. Se è il primo caricamento del documento, "
                "controlla che sia leggibile: un PDF scansionato (immagine) non contiene testo."
            ],
        )
    process_node, process_hit, notes = _process_node(composition, existing, planner, threshold)
    nodes = [process_node]
    composition = _name_process_composite(composition, process_node.name)

    activity_skills = [s for s in composition.skills if s.type is not SkillType.COMPOSITE]
    composite = composition.composite
    skill_node = {s.ref: PROCESS_REF for s in composition.skills}
    skills = list(composition.skills)

    min_skills = int(methodology.taxonomy.get("subprocess_min_skills", 7))
    known_subprocesses = process_hit.subprocesses if process_hit else []
    if len(activity_skills) >= min_skills or known_subprocesses:
        plan = planner.group(
            composition.process_title,
            [SkillSummary(title=s.title, trigger=s.trigger_description) for s in activity_skills],
            known_subprocesses,
        )
        plan = _valid_groups(
            plan,
            len(activity_skills),
            {e.code for e in known_subprocesses},
            int(methodology.taxonomy.get("max_children", 9)),
        )
        replaced: dict[str, SkillDraft] = {}
        new_composites: list[SkillDraft] = []
        for k, group in enumerate(plan.groups, start=1):
            members = [activity_skills[i - 1] for i in group.skills]
            if group.existing_code:
                known = next(e for e in known_subprocesses if e.code == group.existing_code)
                ref = f"node:sp:{known.code}"
                nodes.append(NodeDraft(ref=ref, name=known.name, kind="subprocess", existing_id=known.id))
                for s in members:
                    skill_node[s.ref] = ref
                continue
            ref = f"node:sp:{k}"
            nodes.append(
                NodeDraft(
                    ref=ref,
                    name=group.name.strip(),
                    kind="subprocess",
                    parent_ref=PROCESS_REF,
                    description=group.description,
                    rationale=_group_rationale(group.description, members),
                )
            )
            sub = _subprocess_composite(f"skill:sp:{k}", group.name.strip(), members, write_meta)
            new_composites.append(sub)
            skill_node[sub.ref] = ref
            for s in members:
                skill_node[s.ref] = ref
                replaced[s.ref] = sub
        if new_composites:
            # sub-process composites come after their activities and before the process composite, so that
            # invocations resolve in apply order
            skills = [s for s in skills if s is not composite] + new_composites
            if composite is not None:
                skills.append(_rewire_process_composite(composite, replaced))
        if known_subprocesses and any(g.existing_code for g in plan.groups):
            notes.append(
                "Alcune nuove attività sono state collocate in sottoprocessi esistenti: aggiorna a mano la "
                "loro skill composita se devono comparire nella sequenza."
            )

    composition = composition.model_copy(update={"skills": skills})
    return composition, TaxonomyProposal(nodes=nodes, skill_node=skill_node, notes=notes)
