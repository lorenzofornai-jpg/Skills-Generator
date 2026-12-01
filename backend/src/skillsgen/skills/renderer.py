"""Render a structured SkillDocument as an Agent Skills compatible SKILL.md (ADR 0002)."""

from typing import Any

import yaml

from skillsgen.domain.models import Section
from skillsgen.domain.schemas import Element, SkillDocument
from skillsgen.methodology import Methodology

LOCK_MARKER = "⚑locked"


def _frontmatter(doc: SkillDocument) -> str:
    data: dict[str, Any] = {
        "name": doc.name,
        "description": doc.trigger_description,
        "metadata": {
            "skill_id": doc.code,
            "title": doc.title,
            "version": doc.version,
            "node": doc.primary_node.code,
            "node_path": doc.primary_node.path,
            "nodes_secondary": [n.code for n in doc.secondary_nodes],
            "type": doc.type.value,
            "status": doc.status.value,
            "owner": doc.owner,
            "confidence": round(doc.confidence, 2),
            "methodology_version": doc.methodology_version,
        },
    }
    body = yaml.safe_dump(data, allow_unicode=True, sort_keys=False, width=100).strip()
    return f"---\n{body}\n---"


def _element_line(el: Element, *, citations: bool, lock_marker: bool) -> str:
    parts = [el.text.strip()]
    if citations and el.sources:
        parts.append(" ".join(f"[src:{s.short()}]" for s in el.sources))
    if lock_marker and el.locked:
        parts.append(LOCK_MARKER)
    return " ".join(parts)


def render_skill_md(
    doc: SkillDocument,
    methodology: Methodology,
    *,
    citations: bool | None = None,
    sections: list[str] | None = None,
) -> str:
    """Render the skill. `citations=False` strips [src:…] for external export."""
    render_opts = methodology.skill.render
    cite = render_opts.get("inline_citations", True) if citations is None else citations
    lock = render_opts.get("show_lock_marker", True)

    out = [_frontmatter(doc), "", f"# {doc.title}"]
    for spec in methodology.skill.sections:
        if sections is not None and spec.id.value not in sections:
            continue
        elements = doc.section(spec.id)
        extra = doc.resources if spec.id is Section.RESOURCES else []
        if not elements and not extra:
            continue
        out += ["", f"## {spec.heading}"]
        for i, el in enumerate(elements, start=1):
            prefix = f"{i}." if spec.numbered else "-"
            key = f"{el.key}: " if spec.id is Section.RULES else ""
            out.append(f"{prefix} {key}{_element_line(el, citations=cite, lock_marker=lock)}")
        out += [f"- {r}" for r in extra]

    return "\n".join(out) + "\n"
