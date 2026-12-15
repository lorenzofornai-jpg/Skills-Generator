"""Persist proposed changesets and apply approved operations. The only writer of taxonomy and skills."""

import re
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from skillsgen.changesets.builder import ProposedChangeset
from skillsgen.changesets.operations import OpType
from skillsgen.domain.models import (
    Changeset,
    ChangesetOrigin,
    ChangesetStatus,
    Chunk,
    Decision,
    Document,
    DocumentVersion,
    ElementSource,
    ElementStatus,
    Entity,
    EntityKind,
    EntityLink,
    NodeAlias,
    NodeStatus,
    Operation,
    Section,
    Skill,
    SkillElement,
    SkillNodeLink,
    SkillStatus,
    SkillType,
    SkillVersion,
    TaxonomyNode,
)
from skillsgen.methodology import Methodology
from skillsgen.skills.repository import load_skill_document
from skillsgen.skills.versioning import next_version

REF_KEYS = {"skill_ref": "skill_id", "node_ref": "node_id", "parent_ref": "parent_id"}
APPROVED = {Decision.APPROVED, Decision.AUTO_APPROVED}
DECISIONAL_KINDS = {"rule", "threshold", "control"}


def save_changeset(
    session: Session,
    tenant_id: UUID,
    proposed: ProposedChangeset,
    *,
    document_version_id: UUID | None = None,
    created_by: str = "system",
) -> Changeset:
    """Store a proposal for review; refs to objects that already exist become ids."""
    cs = Changeset(
        tenant_id=tenant_id,
        origin=proposed.origin,
        status=ChangesetStatus.IN_REVIEW,
        document_version_id=document_version_id,
        created_by=created_by,
        summary=proposed.summary,
        notes=proposed.notes,
    )
    session.add(cs)
    session.flush()
    for op in proposed.operations:
        payload = dict(op.payload)
        for ref_key, id_key in REF_KEYS.items():
            ref = payload.get(ref_key)
            if ref in proposed.existing_refs:
                payload[id_key] = str(proposed.existing_refs[ref])
                del payload[ref_key]
        structured = payload.get("structured")
        if isinstance(structured, dict) and structured.get("invoke_skill") in proposed.existing_refs:
            payload["structured"] = {
                **structured,
                "invoke_skill": str(proposed.existing_refs[structured["invoke_skill"]]),
            }
        if "invokes" in payload:
            payload["invokes"] = [str(proposed.existing_refs.get(r, r)) for r in payload["invokes"]]
        session.add(
            Operation(
                tenant_id=tenant_id,
                changeset_id=cs.id,
                seq=op.seq,
                op_type=op.op_type.value,
                target_type=op.target_type,
                target_id=op.target_id,
                payload={**payload, **({"target_ref": op.target_ref} if op.target_ref else {})},
                before=op.before,
                risk=op.risk,
                decision=op.decision,
                confidence=op.confidence,
                rationale=op.rationale,
            )
        )
    session.flush()
    return cs


# declared usage of a skill (ADR 0008), set only by people
USAGE_FIELDS = {"usage_execute", "usage_validate_action", "usage_validate_output"}


@dataclass
class ApplyResult:
    applied: int = 0
    pending: int = 0
    skipped: int = 0
    created_nodes: list[str] = field(default_factory=list)
    created_skills: list[str] = field(default_factory=list)
    updated_skills: list[str] = field(default_factory=list)


class _Applier:
    def __init__(self, session: Session, cs: Changeset, methodology: Methodology) -> None:
        self.s = session
        self.cs = cs
        self.m = methodology
        self.tenant_id = cs.tenant_id
        self.refs: dict[str, Any] = {}  # ref -> created ORM object
        self.touched: dict[UUID, set[str]] = {}  # skill id -> change kinds
        self.new_skills: set[UUID] = set()
        self.created_nodes: list[str] = []

    # ---------------------------------------------------------------- helpers

    def _resolve(self, payload: dict[str, Any], ref_key: str, id_key: str) -> UUID | None:
        if payload.get(id_key):
            return UUID(str(payload[id_key]))
        ref = payload.get(ref_key)
        if ref is None:
            return None
        obj = self.refs.get(ref)
        if obj is None:
            raise ValueError(f"Unresolved reference {ref} (was its operation rejected?)")
        return UUID(str(obj.id))

    def _next_skill_code(self) -> str:
        codes = self.s.scalars(select(Skill.code)).all()
        nums = [int(m.group(1)) for c in codes if (m := re.fullmatch(r"SK-(\d+)", c))]
        return f"SK-{max(nums, default=0) + 1:04d}"

    def _former_codes(self) -> list[str]:
        """Codes left behind by moved nodes: never handed out again, they still redirect to the node."""
        return list(self.s.scalars(select(NodeAlias.alias).where(NodeAlias.reason == "former_code")))

    def _node_code_and_path(
        self, parent: TaxonomyNode | None, code: str | None = None
    ) -> tuple[str, str, int]:
        """Domains carry the code chosen by the user (C, S, G); other roots are P-01, P-02...; children
        extend the parent code with two digits (C.01, C.01.03), never reusing a number."""
        if parent is None:
            if code:
                return code, code, 1
            root_codes = [
                *self.s.scalars(select(TaxonomyNode.code).where(TaxonomyNode.parent_id.is_(None))),
                *self._former_codes(),
            ]
            n = (
                max((int(m.group(1)) for c in root_codes if (m := re.fullmatch(r"P-(\d+)", c))), default=0)
                + 1
            )
            return f"P-{n:02d}", f"P{n:02d}", 1
        child_codes = [
            *self.s.scalars(select(TaxonomyNode.code).where(TaxonomyNode.parent_id == parent.id)),
            *self._former_codes(),
        ]
        suffix = re.compile(re.escape(parent.code) + r"\.(\d+)")
        n = max((int(m.group(1)) for c in child_codes if (m := suffix.fullmatch(c))), default=0) + 1
        return f"{parent.code}.{n:02d}", f"{parent.path}.{n:02d}", parent.depth + 1

    def _find_chunk(self, source: dict[str, str]) -> Chunk | None:
        return self.s.scalar(
            select(Chunk)
            .join(DocumentVersion, DocumentVersion.id == Chunk.document_version_id)
            .join(Document, Document.id == DocumentVersion.document_id)
            .where(
                Document.code == source["document_code"],
                DocumentVersion.version_label == source["version"],
                Chunk.locator == source["locator"],
            )
            .order_by(DocumentVersion.created_at.desc())
            .limit(1)
        )

    def _link_sources(
        self, element_id: UUID, sources: list[dict[str, str]], support: str = "supports"
    ) -> None:
        for src in sources:
            chunk = self._find_chunk(src)
            if chunk is None:
                continue
            row = self.s.scalar(
                select(ElementSource).where(
                    ElementSource.element_id == element_id, ElementSource.chunk_id == chunk.id
                )
            )
            if row is None:
                self.s.add(
                    ElementSource(
                        tenant_id=self.tenant_id, element_id=element_id, chunk_id=chunk.id, support=support
                    )
                )
            else:
                row.support = support
        self.s.flush()

    def _sources_of_document(self, element_id: UUID, document_code: str) -> list[ElementSource]:
        return list(
            self.s.scalars(
                select(ElementSource)
                .join(Chunk, Chunk.id == ElementSource.chunk_id)
                .join(DocumentVersion, DocumentVersion.id == Chunk.document_version_id)
                .join(Document, Document.id == DocumentVersion.document_id)
                .where(ElementSource.element_id == element_id, Document.code == document_code)
            )
        )

    def _apply_sources(self, element_id: UUID, payload: dict[str, Any]) -> None:
        """Link payload sources; `replace_document` first drops older sources of that document."""
        code = payload.get("replace_document")
        if code:
            for row in self._sources_of_document(element_id, code):
                self.s.delete(row)
            self.s.flush()
        self._link_sources(element_id, payload.get("sources", []))

    def _link_entities(self, element_id: UUID, payload: dict[str, Any]) -> None:
        groups = (
            (EntityKind.ROLE, "actors", "responsible"),
            (EntityKind.SYSTEM, "systems", "uses"),
            (EntityKind.BUSINESS_OBJECT, "business_objects", "involves"),
        )
        for kind, key, relation in groups:
            for name in payload.get(key) or []:
                entity = self.s.scalar(
                    select(Entity).where(Entity.kind == kind, func.lower(Entity.name) == name.lower())
                )
                if entity is None:
                    entity = Entity(tenant_id=self.tenant_id, kind=kind, name=name)
                    self.s.add(entity)
                    self.s.flush()
                self.s.add(
                    EntityLink(
                        tenant_id=self.tenant_id,
                        entity_id=entity.id,
                        target_type="element",
                        target_id=element_id,
                        relation=relation,
                    )
                )

    # ---------------------------------------------------------------- operations

    def create_node(self, op: Operation) -> None:
        p = op.payload
        parent_id = self._resolve(p, "parent_ref", "parent_id")
        parent = self.s.get(TaxonomyNode, parent_id) if parent_id else None
        kind = p.get("kind", "process")
        code, path, depth = self._node_code_and_path(parent, p.get("code") if kind == "domain" else None)
        node = TaxonomyNode(
            tenant_id=self.tenant_id,
            code=code,
            name=p["name"],
            kind=kind,
            locked=kind == "domain",  # level 1 belongs to the user: automatic processes never change it
            # a node written by hand keeps its name and description through automatic reorganisations
            locked_fields=["description", "name"] if self.cs.origin is ChangesetOrigin.USER else [],
            description=p.get("description", ""),
            parent_id=parent_id,
            path=path,
            depth=depth,
            methodology_version=self.m.version,
        )
        self.s.add(node)
        self.s.flush()
        self.refs[p["target_ref"]] = node
        self.created_nodes.append(node.code)
        op.target_id = node.id

    def create_skill(self, op: Operation) -> None:
        p = op.payload
        node_id = self._resolve(p, "node_ref", "node_id")
        skill = Skill(
            tenant_id=self.tenant_id,
            code=self._next_skill_code(),
            name=p["name"],
            title=p["title"],
            type=SkillType(p["type"]),
            status=SkillStatus.DRAFT,
            version=self.m.composition.get("first_skill_version", "0.1.0"),
            trigger_description=p["trigger_description"],
            trigger_tests=p.get("trigger_tests", []),
            confidence=p.get("confidence", 0.0),
            methodology_version=self.m.version,
            # title and description written by hand stay as the user wrote them
            locked_fields=(
                ["title", "trigger_description"] if self.cs.origin is ChangesetOrigin.USER else []
            ),
        )
        self.s.add(skill)
        self.s.flush()
        if node_id:
            self.s.add(SkillNodeLink(tenant_id=self.tenant_id, skill_id=skill.id, node_id=node_id))
        self.refs[p["target_ref"]] = skill
        self.new_skills.add(skill.id)
        self.touched.setdefault(skill.id, set())
        op.target_id = skill.id

    def add_element(self, op: Operation) -> None:
        p = op.payload
        skill_id = self._resolve(p, "skill_ref", "skill_id")
        assert skill_id is not None
        position = self.s.scalar(
            select(func.coalesce(func.max(SkillElement.position), 0)).where(SkillElement.skill_id == skill_id)
        )
        key = p["key"]
        if skill_id not in self.new_skills:  # enriching: keys must stay unique within the skill
            prefix = re.match(r"[A-Z]+", key)
            prefix_s = prefix.group(0) if prefix else "X"
            keys = self.s.scalars(select(SkillElement.key).where(SkillElement.skill_id == skill_id)).all()
            nums = [int(k[len(prefix_s) :]) for k in keys if re.fullmatch(prefix_s + r"\d+", k)]
            key = f"{prefix_s}{max(nums, default=0) + 1}"
        element = SkillElement(
            tenant_id=self.tenant_id,
            skill_id=skill_id,
            key=key,
            section=Section(p["section"]),
            kind=p["kind"],
            position=(position or 0) + 1,
            text=p["text"],
            structured=self._resolve_invocation(p.get("structured")),
            confidence=p.get("confidence", 0.0),
            locked=self.cs.origin is ChangesetOrigin.USER,
            methodology_version=self.m.version,
        )
        self.s.add(element)
        self.s.flush()
        self._link_sources(element.id, p.get("sources", []))
        self._link_entities(element.id, p)
        self.touched.setdefault(skill_id, set()).add(p["kind"])
        op.target_id = element.id

    def _resolve_invocation(self, structured: dict[str, Any] | None) -> dict[str, Any] | None:
        if not structured or "invoke_skill" not in structured:
            return structured
        target = structured["invoke_skill"]
        skill = self.refs.get(target)
        if skill is None:
            try:
                skill = self.s.get(Skill, UUID(str(target)))
            except ValueError:
                skill = None
        return {**structured, "invoke_skill": skill.code if skill else target}

    def update_element_source(self, op: Operation) -> None:
        assert op.target_id is not None
        self._apply_sources(op.target_id, op.payload)
        element = self.s.get(SkillElement, op.target_id)
        if element is not None:
            self.touched.setdefault(element.skill_id, set()).add("source_update")

    def update_skill(self, op: Operation) -> None:
        """Human edit of skill metadata: edited fields become locked."""
        assert op.target_id is not None
        skill = self.s.get(Skill, op.target_id)
        if skill is None:
            raise ValueError("Skill not found")
        fields = op.payload.get("fields", {})
        for name in USAGE_FIELDS | {"title", "trigger_description", "trigger_tests", "owner"}:
            if name in fields:
                setattr(skill, name, fields[name])
        if op.payload.get("lock", True):  # usage is only ever set by people: nothing to lock it against
            skill.locked_fields = sorted(set(skill.locked_fields or []) | (set(fields) - USAGE_FIELDS))
        self.touched.setdefault(skill.id, set()).add("reword")

    def update_element(self, op: Operation) -> None:
        """Human edit (or approved suggestion) of an element. Human edits lock the element."""
        assert op.target_id is not None
        element = self.s.get(SkillElement, op.target_id)
        if element is None:
            raise ValueError("Element not found")
        p = op.payload
        if "text" in p:
            element.text = p["text"]
        if "structured" in p:
            element.structured = p["structured"]
        if "section" in p:
            element.section = Section(p["section"])
        if "kind" in p:
            element.kind = p["kind"]
        if "locked" in p:
            element.locked = bool(p["locked"])
        elif self.cs.origin is ChangesetOrigin.USER:
            element.locked = True
        if "sources" in p or "replace_document" in p:
            self._apply_sources(element.id, p)
        if p.get("deprecate"):
            element.status = ElementStatus.DEPRECATED
            self.touched.setdefault(element.skill_id, set()).add(element.kind)
            return
        content_changed = any(k in p for k in ("text", "structured", "section", "kind"))
        if "text" in p:
            element.embedding = None
        kind = element.kind if content_changed else "reword"
        if content_changed and "structured" not in p and element.kind in DECISIONAL_KINDS:
            kind = "reword"  # wording of a rule without changing its condition
        self.touched.setdefault(element.skill_id, set()).add(kind)

    def deprecate_element(self, op: Operation) -> None:
        assert op.target_id is not None
        element = self.s.get(SkillElement, op.target_id)
        if element is None:
            raise ValueError("Element not found")
        element.status = ElementStatus.DEPRECATED
        self.touched.setdefault(element.skill_id, set()).add(element.kind)

    def resolve_conflict(self, op: Operation) -> None:
        """Approved conflict: `resolution` says which statement wins. The losing sources are kept with
        support="contradicts", so the disagreement stays visible and auditable."""
        assert op.target_id is not None
        element = self.s.get(SkillElement, op.target_id)
        if element is None:
            raise ValueError("Element not found")
        p = op.payload
        candidate = p["candidate"]
        if p.get("resolution") == "candidate":
            candidate_docs = {s["document_code"] for s in candidate.get("sources", [])}
            for row in self.s.scalars(select(ElementSource).where(ElementSource.element_id == element.id)):
                chunk = self.s.get(Chunk, row.chunk_id)
                version = self.s.get(DocumentVersion, chunk.document_version_id) if chunk else None
                doc = self.s.get(Document, version.document_id) if version else None
                if doc is not None and doc.code not in candidate_docs:
                    row.support = "contradicts"
            element.text = candidate["text"]
            element.structured = candidate.get("structured")
            element.embedding = None
            self._link_sources(element.id, candidate.get("sources", []))
            self.touched.setdefault(element.skill_id, set()).add(element.kind)
        else:
            self._link_sources(element.id, candidate.get("sources", []), support="contradicts")
            self.touched.setdefault(element.skill_id, set()).add("source_update")

    def rename_node(self, op: Operation) -> None:
        assert op.target_id is not None
        node = self.s.get(TaxonomyNode, op.target_id)
        if node is None:
            raise ValueError("Node not found")
        new_name = op.payload["name"]
        if new_name != node.name:
            self.s.add(
                NodeAlias(tenant_id=self.tenant_id, node_id=node.id, alias=node.name, reason="former_name")
            )
            node.name = new_name
            if self.cs.origin is ChangesetOrigin.USER:
                node.locked_fields = sorted(set(node.locked_fields or []) | {"name"})

    def update_node(self, op: Operation) -> None:
        assert op.target_id is not None
        node = self.s.get(TaxonomyNode, op.target_id)
        if node is None:
            raise ValueError("Node not found")
        if "description" in op.payload:
            node.description = op.payload["description"]
            if self.cs.origin is ChangesetOrigin.USER:
                node.locked_fields = sorted(set(node.locked_fields or []) | {"description"})

    def move_node(self, op: Operation) -> None:
        """New parent for a node and its whole branch. IDs stay; codes and paths are recomputed and every
        old code becomes an alias (former_code), so references by code keep resolving."""
        assert op.target_id is not None
        node = self.s.get(TaxonomyNode, op.target_id)
        if node is None:
            raise ValueError("Node not found")
        parent_id = op.payload.get("parent_id")
        parent = self.s.get(TaxonomyNode, UUID(str(parent_id))) if parent_id else None
        if parent_id and parent is None:
            raise ValueError("Parent not found")
        if node.kind == "domain":
            raise ValueError("Un dominio di livello 1 non si sposta")
        if parent is not None and (parent.id == node.id or parent.path.startswith(node.path + ".")):
            raise ValueError("Un nodo non può essere spostato sotto sé stesso o sotto un suo discendente")
        if parent is not None and parent.status is not NodeStatus.ACTIVE:
            raise ValueError("Il nuovo padre non è attivo")
        if parent is not None and parent.id == node.parent_id:
            return
        old_code, old_path, old_depth = node.code, node.path, node.depth
        branch = [n for n in self.s.scalars(select(TaxonomyNode)) if n.path.startswith(old_path + ".")]
        new_code, new_path, new_depth = self._node_code_and_path(parent)
        for n in [node, *branch]:
            self.s.add(NodeAlias(tenant_id=self.tenant_id, node_id=n.id, alias=n.code, reason="former_code"))
            if n is not node:
                n.code = new_code + n.code[len(old_code) :]
                n.path = new_path + n.path[len(old_path) :]
                n.depth = n.depth - old_depth + new_depth
        node.code, node.path, node.depth = new_code, new_path, new_depth
        node.parent_id = parent.id if parent else None
        node.kind = "process" if parent is None or parent.kind == "domain" else "subprocess"
        for n in branch:
            n.kind = "subprocess"
        if self.cs.origin is ChangesetOrigin.USER:
            node.locked_fields = sorted(set(node.locked_fields or []) | {"parent"})
        self.s.flush()

    def deprecate_skill(self, op: Operation) -> None:
        """Delete a skill without erasing it: it disappears from lists, search, MCP and export; its versions
        stay for audit. Composites that invoked it lose that step (and get a new version)."""
        assert op.target_id is not None
        skill = self.s.get(Skill, op.target_id)
        if skill is None:
            raise ValueError("Skill not found")
        self._retire_skill(skill)

    def _retire_skill(self, skill: Skill) -> None:
        skill.status = SkillStatus.DEPRECATED
        skill.embedding = None
        self.touched.pop(skill.id, None)
        invoking = self.s.scalars(
            select(SkillElement).where(
                SkillElement.status == ElementStatus.ACTIVE,
                SkillElement.skill_id != skill.id,
                SkillElement.structured["invoke_skill"].astext == skill.code,
            )
        )
        for element in invoking:
            element.status = ElementStatus.DEPRECATED
            self.touched.setdefault(element.skill_id, set()).add("step")
        self.s.flush()

    def deprecate_node(self, op: Operation) -> None:
        """Delete a node with its whole branch: nodes and the skills that live there leave the taxonomy.
        Ids, codes and history stay (codes are never handed out again)."""
        assert op.target_id is not None
        node = self.s.get(TaxonomyNode, op.target_id)
        if node is None:
            raise ValueError("Node not found")
        branch = [
            n
            for n in self.s.scalars(select(TaxonomyNode).where(TaxonomyNode.status == NodeStatus.ACTIVE))
            if n.id == node.id or n.path.startswith(node.path + ".")
        ]
        ids = {n.id for n in branch}
        skills = self.s.scalars(
            select(Skill)
            .join(SkillNodeLink, SkillNodeLink.skill_id == Skill.id)
            .where(SkillNodeLink.node_id.in_(ids), SkillNodeLink.role == "primary")
            .where(Skill.status != SkillStatus.DEPRECATED)
        ).all()
        for skill in skills:
            self._retire_skill(skill)
        for n in branch:
            n.status = NodeStatus.DEPRECATED
        self.s.flush()

    # ---------------------------------------------------------------- publish

    def publish(self, result: ApplyResult) -> None:
        result.created_nodes.extend(self.created_nodes)
        for skill_id, kinds in self.touched.items():
            skill = self.s.get(Skill, skill_id)
            assert skill is not None
            if skill_id in self.new_skills:
                result.created_skills.append(skill.code)
            else:
                skill.version = next_version(skill.version, kinds, self.m)
                result.updated_skills.append(skill.code)
            skill.status = SkillStatus.PUBLISHED
            skill.embedding = None  # content or metadata changed: re-embedded by search.indexing
            self.s.flush()
            doc = load_skill_document(self.s, skill)
            self.s.add(
                SkillVersion(
                    tenant_id=self.tenant_id,
                    skill_id=skill.id,
                    version=skill.version,
                    snapshot=doc.model_dump(mode="json"),
                    changelog=self.cs.summary,
                    changeset_id=self.cs.id,
                )
            )


HANDLERS = {
    OpType.CREATE_NODE: _Applier.create_node,
    OpType.CREATE_SKILL: _Applier.create_skill,
    OpType.ADD_ELEMENT: _Applier.add_element,
    OpType.UPDATE_ELEMENT_SOURCE: _Applier.update_element_source,
    OpType.UPDATE_SKILL: _Applier.update_skill,
    OpType.UPDATE_ELEMENT: _Applier.update_element,
    # a suggestion reaches apply only after explicit human approval: it is then applied like an update
    OpType.SUGGEST_ELEMENT_CHANGE: _Applier.update_element,
    OpType.DEPRECATE_ELEMENT: _Applier.deprecate_element,
    OpType.FLAG_CONFLICT: _Applier.resolve_conflict,
    OpType.RENAME_NODE: _Applier.rename_node,
    OpType.UPDATE_NODE: _Applier.update_node,
    OpType.MOVE_NODE: _Applier.move_node,
    OpType.DEPRECATE_NODE: _Applier.deprecate_node,
    OpType.DEPRECATE_SKILL: _Applier.deprecate_skill,
}


def apply_changeset(
    session: Session,
    changeset: Changeset,
    methodology: Methodology,
    *,
    approve_all: bool = False,
) -> ApplyResult:
    """Apply approved operations in order. `approve_all` approves pending ones first (human approval
    of the whole changeset). Rejected operations are skipped, together with anything that depends on them."""
    applier = _Applier(session, changeset, methodology)
    result = ApplyResult()
    ops = session.scalars(
        select(Operation).where(Operation.changeset_id == changeset.id).order_by(Operation.seq)
    ).all()
    for op in ops:
        if op.applied_at is not None:
            continue
        if op.decision is Decision.PENDING and approve_all:
            op.decision = Decision.APPROVED
        if op.decision is Decision.PENDING:
            result.pending += 1
            continue
        if op.decision not in APPROVED:
            result.skipped += 1
            continue
        handler = HANDLERS.get(OpType(op.op_type))
        if handler is None:
            raise NotImplementedError(f"Operation {op.op_type} is not supported yet")
        try:
            handler(applier, op)
        except ValueError:
            result.skipped += 1  # depends on a rejected operation
            continue
        op.applied_at = datetime.now(UTC)
        result.applied += 1
    applier.publish(result)
    if result.pending:
        changeset.status = ChangesetStatus.IN_REVIEW
    elif ops and all(op.decision is Decision.REJECTED for op in ops):
        changeset.status = ChangesetStatus.REJECTED
    else:
        changeset.status = ChangesetStatus.APPLIED
    session.flush()
    return result
