"""Checks of a new skill against Anthropic's skill authoring best practices.

The limits and patterns come from the methodology (`best_practices`), so they change with the guide
without touching the code. The result is a list of notes shown in Review: nothing is blocked.
"""

import re
from collections.abc import Iterable

from skillsgen.domain.models import Section
from skillsgen.methodology import Methodology


def best_practice_issues(
    *,
    title: str,
    name: str,
    description: str,
    trigger_tests: Iterable[str],
    elements: Iterable[tuple[Section, str]],
    methodology: Methodology,
    composite: bool = False,
) -> list[str]:
    bp = methodology.best_practices
    if not bp:
        return []
    issues: list[str] = []

    max_name = int(bp.get("name_max_chars", 64))
    if len(name) > max_name or not re.fullmatch(r"[a-z0-9-]+", name or "-"):
        issues.append(f"nome «{name}»: massimo {max_name} caratteri, solo minuscole, numeri e trattini")
    reserved = [w for w in bp.get("name_reserved_words", []) if w in name]
    if reserved:
        issues.append(f"il nome contiene parole riservate: {', '.join(reserved)}")

    desc = description.strip()
    low = desc.lower()
    max_desc = int(bp.get("description_max_chars", 1024))
    if not desc:
        issues.append("descrizione d'uso vuota")
    elif len(desc) > max_desc:
        issues.append(f"descrizione d'uso di {len(desc)} caratteri (massimo {max_desc})")
    if re.search(r"<[a-zA-Z/][^>]*>", desc):
        issues.append("la descrizione d'uso contiene tag XML")
    if any(p in low for p in bp.get("description_second_person", [])):
        issues.append("descrizione d'uso non in terza persona: finisce nel prompt di sistema dell'agente")
    markers = bp.get("description_when_markers", [])
    if desc and markers and not any(m in low for m in markers):
        issues.append("la descrizione d'uso non dice quando usare la skill")

    elements = list(elements)
    sections = {s for s, _ in elements}
    lines = len(elements) + 2 * len(sections) + 4  # one line per element, heading and spacing per section
    if lines > int(bp.get("body_max_lines", 500)):
        issues.append(f"circa {lines} righe: oltre il limite consigliato, dividere la skill")

    if not composite and len([t for t in trigger_tests if t.strip()]) < int(bp.get("min_trigger_tests", 3)):
        issues.append("meno di 3 frasi di test per verificare che gli agenti trovino la skill")

    patterns = [re.compile(p, re.IGNORECASE) for p in bp.get("time_sensitive_patterns", [])]
    dated = [
        text
        for section, text in elements
        if section is not Section.SUPERSEDED and any(p.search(text) for p in patterns)
    ]
    if dated:
        example = dated[0] if len(dated[0]) <= 90 else dated[0][:87] + "…"
        issues.append(
            f"{len(dated)} elementi con date o anni, da verificare che restino validi (es. «{example}»)"
        )
    return issues


__all__ = ["best_practice_issues"]
