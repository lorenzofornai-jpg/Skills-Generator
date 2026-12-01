"""Export skills in the Agent Skills layout: one folder per skill with SKILL.md (+ references/)."""

import io
import zipfile
from collections.abc import Iterable

from skillsgen.domain.schemas import SkillDocument
from skillsgen.methodology import Methodology
from skillsgen.skills.renderer import render_skill_md


def export_zip(docs: Iterable[SkillDocument], methodology: Methodology, *, citations: bool = True) -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as zf:
        for doc in docs:
            zf.writestr(f"{doc.name}/SKILL.md", render_skill_md(doc, methodology, citations=citations))
    return buffer.getvalue()
