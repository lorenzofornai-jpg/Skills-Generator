"""Changes proposed by agents through MCP: always a pending changeset (origin=mcp_proposal) for review."""

from uuid import UUID

from sqlalchemy.orm import Session

from skillsgen.changesets.apply import save_changeset
from skillsgen.changesets.builder import ProposedChangeset, ProposedOperation
from skillsgen.changesets.operations import OpType
from skillsgen.changesets.user_edits import _element, _skill
from skillsgen.domain.models import Changeset, ChangesetOrigin, Decision, Risk, Section
from skillsgen.skills import SECTION_PREFIX

HIGH_RISK_SECTIONS = {Section.RULES, Section.CONTROLS}


def propose_change(
    session: Session,
    tenant_id: UUID,
    *,
    skill_code: str,
    change_type: str,
    text: str,
    rationale: str,
    author: str,
    element_key: str | None = None,
    section: str | None = None,
) -> Changeset:
    skill = _skill(session, skill_code)
    why = f"Proposta da {author}: {rationale}".strip()
    if change_type == "add":
        sec = Section(section or "procedure")
        op = ProposedOperation(
            seq=1,
            op_type=OpType.ADD_ELEMENT,
            target_type="element",
            payload={
                "skill_id": str(skill.id),
                "key": f"{SECTION_PREFIX[sec]}0",
                "section": sec.value,
                "kind": "rule" if sec is Section.RULES else "item",
                "text": text,
                "confidence": 0.5,
                "sources": [],
            },
            risk=Risk.HIGH if sec in HIGH_RISK_SECTIONS else Risk.LOW,
            confidence=0.5,
            rationale=why,
        )
    elif change_type in ("modify", "remove"):
        if not element_key:
            raise ValueError("element_key è obbligatorio per modify e remove")
        element = _element(session, skill, element_key)
        payload = {"deprecate": True} if change_type == "remove" else {"text": text}
        op = ProposedOperation(
            seq=1,
            op_type=OpType.SUGGEST_ELEMENT_CHANGE,
            target_type="element",
            target_id=element.id,
            payload=payload,
            before={"text": element.text},
            risk=Risk.HIGH if element.section in HIGH_RISK_SECTIONS else Risk.LOW,
            confidence=0.5,
            rationale=why,
        )
    else:
        raise ValueError("change_type deve essere modify, add o remove")
    op.decision = Decision.PENDING
    proposed = ProposedChangeset(
        origin=ChangesetOrigin.MCP_PROPOSAL,
        summary=f"{skill_code}: proposta di {author} ({change_type})",
        operations=[op],
    )
    return save_changeset(session, tenant_id, proposed, created_by=author)
