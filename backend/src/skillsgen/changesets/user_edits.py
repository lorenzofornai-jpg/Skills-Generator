"""Human edits. Each edit is a one-operation changeset (origin=user), approved by its author and applied
at once: history, versioning and snapshots work exactly as for uploads. Edited content becomes locked."""

import re
from typing import Any
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from skillsgen.changesets.apply import USAGE_FIELDS, ApplyResult, apply_changeset, save_changeset
from skillsgen.changesets.builder import ProposedChangeset, ProposedOperation
from skillsgen.changesets.operations import OpType
from skillsgen.domain.models import (
    ChangesetOrigin,
    Decision,
    ElementStatus,
    NodeStatus,
    Risk,
    Section,
    Skill,
    SkillElement,
    SkillStatus,
    SkillType,
    TaxonomyNode,
)
from skillsgen.methodology import Methodology
from skillsgen.skills import SECTION_PREFIX, slugify

SKILL_FIELDS = {"title", "trigger_description", "trigger_tests", "owner", *USAGE_FIELDS}
ELEMENT_FIELDS = {"text", "structured", "section", "kind", "locked"}


class NotFoundError(LookupError):
    pass


def _run(
    session: Session,
    tenant_id: UUID,
    methodology: Methodology,
    user: str,
    summary: str,
    op: ProposedOperation,
) -> ApplyResult:
    op.decision = Decision.APPROVED
    proposed = ProposedChangeset(origin=ChangesetOrigin.USER, summary=summary, operations=[op])
    cs = save_changeset(session, tenant_id, proposed, created_by=user)
    return apply_changeset(session, cs, methodology)


def _skill(session: Session, code: str) -> Skill:
    skill = session.scalar(select(Skill).where(Skill.code == code))
    if skill is None:
        raise NotFoundError(f"Skill {code} not found")
    return skill


def _element(session: Session, skill: Skill, key: str) -> SkillElement:
    element = session.scalar(
        select(SkillElement).where(
            SkillElement.skill_id == skill.id,
            SkillElement.key == key,
            SkillElement.status == ElementStatus.ACTIVE,
        )
    )
    if element is None:
        raise NotFoundError(f"Element {key} not found in {skill.code}")
    return element


def edit_skill(
    session: Session, tenant_id: UUID, code: str, fields: dict[str, Any], m: Methodology, user: str
) -> ApplyResult:
    skill = _skill(session, code)
    fields = {k: v for k, v in fields.items() if k in SKILL_FIELDS}
    if USAGE_FIELDS & fields.keys():
        usage = {k: fields.get(k, getattr(skill, k)) for k in USAGE_FIELDS}
        if not any(usage.values()):
            raise ValueError("Scegli almeno un uso: esecuzione, validazione dell'azione o dell'output")
    before = {k: getattr(skill, k) for k in fields}
    op = ProposedOperation(
        seq=1,
        op_type=OpType.UPDATE_SKILL,
        target_type="skill",
        target_id=skill.id,
        payload={"fields": fields},
        before=before,
        risk=Risk.LOW,
        confidence=1.0,
        rationale="Modifica manuale",
    )
    return _run(session, tenant_id, m, user, f"{code}: modifica metadati ({', '.join(fields)})", op)


def edit_element(
    session: Session, tenant_id: UUID, code: str, key: str, changes: dict[str, Any], m: Methodology, user: str
) -> ApplyResult:
    skill = _skill(session, code)
    element = _element(session, skill, key)
    changes = {k: v for k, v in changes.items() if k in ELEMENT_FIELDS}
    if "section" in changes:
        changes["section"] = Section(changes["section"]).value
    before = {k: getattr(element, k) for k in changes}
    if "section" in before:
        before["section"] = element.section.value
    op = ProposedOperation(
        seq=1,
        op_type=OpType.UPDATE_ELEMENT,
        target_type="element",
        target_id=element.id,
        payload=changes,
        before=before,
        risk=Risk.LOW,
        confidence=1.0,
        rationale="Modifica manuale",
    )
    return _run(session, tenant_id, m, user, f"{code}/{key}: modifica manuale", op)


def add_element(
    session: Session,
    tenant_id: UUID,
    code: str,
    section: str,
    text: str,
    m: Methodology,
    user: str,
    kind: str = "item",
    structured: dict[str, Any] | None = None,
) -> ApplyResult:
    skill = _skill(session, code)
    sec = Section(section)
    op = ProposedOperation(
        seq=1,
        op_type=OpType.ADD_ELEMENT,
        target_type="element",
        payload={
            "skill_id": str(skill.id),
            "key": f"{SECTION_PREFIX[sec]}0",  # final key assigned at apply
            "section": sec.value,
            "kind": kind,
            "text": text,
            "structured": structured,
            "confidence": 1.0,
            "sources": [],
        },
        risk=Risk.LOW,
        confidence=1.0,
        rationale="Aggiunta manuale",
    )
    return _run(session, tenant_id, m, user, f"{code}: nuovo elemento in {sec.value}", op)


def deprecate_element(
    session: Session, tenant_id: UUID, code: str, key: str, m: Methodology, user: str
) -> ApplyResult:
    skill = _skill(session, code)
    element = _element(session, skill, key)
    op = ProposedOperation(
        seq=1,
        op_type=OpType.DEPRECATE_ELEMENT,
        target_type="element",
        target_id=element.id,
        before={"text": element.text, "status": element.status.value},
        risk=Risk.LOW,
        confidence=1.0,
        rationale="Rimozione manuale",
    )
    return _run(session, tenant_id, m, user, f"{code}/{key}: elemento rimosso", op)


def rename_node(
    session: Session, tenant_id: UUID, node_code: str, name: str, m: Methodology, user: str
) -> ApplyResult:
    node = session.scalar(select(TaxonomyNode).where(TaxonomyNode.code == node_code))
    if node is None:
        raise NotFoundError(f"Node {node_code} not found")
    op = ProposedOperation(
        seq=1,
        op_type=OpType.RENAME_NODE,
        target_type="node",
        target_id=node.id,
        payload={"name": name},
        before={"name": node.name},
        risk=Risk.LOW,
        confidence=1.0,
        rationale="Rinomina manuale (il vecchio nome resta come alias)",
    )
    return _run(session, tenant_id, m, user, f"{node_code}: rinominato in «{name}»", op)


DOMAIN_CODE = re.compile(r"[A-Z][A-Z0-9]{0,3}")


def create_domain(
    session: Session, tenant_id: UUID, code: str, name: str, description: str, m: Methodology, user: str
) -> ApplyResult:
    """A level-1 node. Domains belong to the user: created only here, locked against automatic changes."""
    code = code.strip().upper()
    if not DOMAIN_CODE.fullmatch(code):
        raise ValueError(
            "Il codice di un dominio è una lettera maiuscola, eventualmente seguita da 1-3 caratteri"
        )
    if session.scalar(select(TaxonomyNode).where(TaxonomyNode.code == code)) is not None:
        raise ValueError(f"Esiste già un nodo con codice {code}")
    op = ProposedOperation(
        seq=1,
        op_type=OpType.CREATE_NODE,
        target_type="node",
        target_ref="node:domain",
        payload={"name": name.strip(), "description": description.strip(), "kind": "domain", "code": code},
        risk=Risk.LOW,
        confidence=1.0,
        rationale="Dominio di livello 1 definito dall'utente",
    )
    return _run(session, tenant_id, m, user, f"{code}: nuovo dominio «{name.strip()}»", op)


def create_node(
    session: Session,
    tenant_id: UUID,
    parent_code: str,
    name: str,
    description: str,
    m: Methodology,
    user: str,
) -> tuple[ApplyResult, str]:
    """A process (under a domain) or a sub-process (under a process) added by hand. Name and description
    are the user's: locked against automatic reorganisations. Returns the new code."""
    parent = session.scalar(select(TaxonomyNode).where(TaxonomyNode.code == parent_code))
    if parent is None or parent.status is not NodeStatus.ACTIVE:
        raise NotFoundError(f"Node {parent_code} not found")
    name = name.strip()
    if not name:
        raise ValueError("Il nome del nodo è obbligatorio")
    kind = "process" if parent.kind == "domain" else "subprocess"
    op = ProposedOperation(
        seq=1,
        op_type=OpType.CREATE_NODE,
        target_type="node",
        target_ref="node:manual",
        payload={
            "name": name,
            "description": description.strip(),
            "kind": kind,
            "parent_id": str(parent.id),
        },
        risk=Risk.LOW,
        confidence=1.0,
        rationale="Nodo creato manualmente",
    )
    result = _run(session, tenant_id, m, user, f"{parent_code}: nuovo nodo «{name}»", op)
    return result, result.created_nodes[0]


MANUAL_SKILL_TYPES = {SkillType.PROCEDURAL, SkillType.DECISIONAL, SkillType.REFERENCE}


def create_skill(
    session: Session,
    tenant_id: UUID,
    node_code: str,
    title: str,
    skill_type: SkillType,
    trigger_description: str,
    m: Methodology,
    user: str,
) -> ApplyResult:
    """An empty skill written by hand under a taxonomy node; its content is added in the editor.
    Title and description are the user's: locked."""
    node = session.scalar(select(TaxonomyNode).where(TaxonomyNode.code == node_code))
    if node is None or node.status is not NodeStatus.ACTIVE:
        raise NotFoundError(f"Node {node_code} not found")
    if node.kind == "domain":
        raise ValueError("Una skill si collega a un processo o a un sottoprocesso, non a un dominio")
    if skill_type not in MANUAL_SKILL_TYPES:
        raise ValueError(
            "Una skill composta nasce dai documenti: crea una skill procedurale, decisionale o di riferimento"
        )
    title = title.strip()
    if not title:
        raise ValueError("Il titolo della skill è obbligatorio")
    trigger = trigger_description.strip()
    if not trigger:
        template = m.best_practices.get("default_trigger_activity", "")
        process = node  # the description names the process, not the sub-process
        while process.kind == "subprocess" and process.parent_id is not None:
            parent = session.get(TaxonomyNode, process.parent_id)
            if parent is None:
                break
            process = parent
        trigger = (
            template.format(
                activity=title, process=process.name, activity_lower=title[:1].lower() + title[1:]
            )
            if template
            else title
        )
    op = ProposedOperation(
        seq=1,
        op_type=OpType.CREATE_SKILL,
        target_type="skill",
        target_ref="skill:manual",
        payload={
            "name": slugify(title),
            "title": title,
            "type": skill_type.value,
            "trigger_description": trigger,
            "trigger_tests": [],
            "confidence": 1.0,
            "node_id": str(node.id),
        },
        risk=Risk.LOW,
        confidence=1.0,
        rationale="Skill creata manualmente",
    )
    return _run(session, tenant_id, m, user, f"{node_code}: nuova skill «{title}»", op)


def update_node_description(
    session: Session, tenant_id: UUID, node_code: str, description: str, m: Methodology, user: str
) -> ApplyResult:
    node = session.scalar(select(TaxonomyNode).where(TaxonomyNode.code == node_code))
    if node is None:
        raise NotFoundError(f"Node {node_code} not found")
    op = ProposedOperation(
        seq=1,
        op_type=OpType.UPDATE_NODE,
        target_type="node",
        target_id=node.id,
        payload={"description": description.strip()},
        before={"description": node.description},
        risk=Risk.LOW,
        confidence=1.0,
        rationale="Modifica manuale della descrizione",
    )
    return _run(session, tenant_id, m, user, f"{node_code}: descrizione aggiornata", op)


def move_node(
    session: Session,
    tenant_id: UUID,
    node_code: str,
    parent_code: str | None,
    m: Methodology,
    user: str,
) -> tuple[ApplyResult, str]:
    """Move a node with its whole branch under a new parent (None: to the root). Returns the new code."""
    node = session.scalar(select(TaxonomyNode).where(TaxonomyNode.code == node_code))
    if node is None:
        raise NotFoundError(f"Node {node_code} not found")
    parent = None
    if parent_code:
        parent = session.scalar(select(TaxonomyNode).where(TaxonomyNode.code == parent_code))
        if parent is None:
            raise NotFoundError(f"Node {parent_code} not found")
    if node.kind == "domain":
        raise ValueError("Un dominio di livello 1 non si sposta")
    if parent is not None and (parent.id == node.id or parent.path.startswith(node.path + ".")):
        raise ValueError("Un nodo non può essere spostato sotto sé stesso o sotto un suo discendente")
    if (parent.id if parent else None) == node.parent_id:
        raise ValueError("Il nodo si trova già sotto questo padre")
    target = f"«{parent.name}» ({parent.code})" if parent else "la radice"
    op = ProposedOperation(
        seq=1,
        op_type=OpType.MOVE_NODE,
        target_type="node",
        target_id=node.id,
        payload={"parent_id": str(parent.id) if parent else None},
        before={"parent_id": str(node.parent_id) if node.parent_id else None, "code": node.code},
        risk=Risk.LOW,
        confidence=1.0,
        rationale="Spostamento manuale (i vecchi codici restano come alias)",
    )
    result = _run(session, tenant_id, m, user, f"{node_code}: spostato sotto {target}", op)
    session.refresh(node)
    return result, node.code


def delete_skill(session: Session, tenant_id: UUID, code: str, m: Methodology, user: str) -> ApplyResult:
    """Delete a skill (never erased: history and code stay, it is hidden everywhere)."""
    skill = _skill(session, code)
    if skill.status is SkillStatus.DEPRECATED:
        raise ValueError(f"La skill {code} è già eliminata")
    op = ProposedOperation(
        seq=1,
        op_type=OpType.DEPRECATE_SKILL,
        target_type="skill",
        target_id=skill.id,
        payload={},
        before={"status": skill.status.value, "title": skill.title},
        risk=Risk.LOW,
        confidence=1.0,
        rationale="Eliminazione manuale (lo storico resta)",
    )
    return _run(session, tenant_id, m, user, f"{code}: eliminata «{skill.title}»", op)


def delete_node(session: Session, tenant_id: UUID, code: str, m: Methodology, user: str) -> ApplyResult:
    """Delete a node with its whole branch and the skills that live there (history stays)."""
    node = session.scalar(select(TaxonomyNode).where(TaxonomyNode.code == code))
    if node is None or node.status is not NodeStatus.ACTIVE:
        raise NotFoundError(f"Node {code} not found")
    op = ProposedOperation(
        seq=1,
        op_type=OpType.DEPRECATE_NODE,
        target_type="node",
        target_id=node.id,
        payload={},
        before={"name": node.name, "code": node.code},
        risk=Risk.LOW,
        confidence=1.0,
        rationale="Eliminazione manuale del ramo (lo storico resta)",
    )
    return _run(session, tenant_id, m, user, f"{code}: eliminato «{node.name}» con il suo ramo", op)
