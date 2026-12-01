"""Initial taxonomy (M1): process node from the document, one child node per activity skill.

This is deliberately simple. The emergent algorithm of docs/architecture.md (clustering, placement,
health checks) replaces it in M4; node ids stay stable, so skills keep their links.
"""

from pydantic import BaseModel

from skillsgen.domain.models import SkillType
from skillsgen.skills import Composition


class NodeDraft(BaseModel):
    ref: str
    name: str
    parent_ref: str | None = None
    description: str = ""


class TaxonomyProposal(BaseModel):
    nodes: list[NodeDraft]
    skill_node: dict[str, str]  # skill ref -> node ref (primary link)


def bootstrap_taxonomy(composition: Composition) -> TaxonomyProposal:
    root = NodeDraft(
        ref="node:0",
        name=composition.process_title,
        description=f"Processo descritto in {composition.document_code}.",
    )
    nodes = [root]
    skill_node: dict[str, str] = {}
    for i, skill in enumerate(composition.skills, start=1):
        if skill.type is SkillType.COMPOSITE:
            skill_node[skill.ref] = root.ref
            continue
        node = NodeDraft(ref=f"node:{i}", name=skill.title, parent_ref=root.ref)
        nodes.append(node)
        skill_node[skill.ref] = node.ref
    return TaxonomyProposal(nodes=nodes, skill_node=skill_node)
