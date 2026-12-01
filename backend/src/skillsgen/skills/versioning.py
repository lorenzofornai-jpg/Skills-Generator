"""Semantic versioning of skills, driven by the kinds of change (methodology `versioning`)."""

from collections.abc import Iterable

from skillsgen.methodology import Methodology


def next_version(current: str, change_kinds: Iterable[str], methodology: Methodology) -> str:
    major, minor, patch = (int(p) for p in current.split("."))
    kinds = set(change_kinds)
    rules = methodology.versioning
    if kinds & set(rules.get("major_when", [])):
        return f"{major + 1}.0.0"
    if kinds & set(rules.get("minor_when", [])):
        return f"{major}.{minor + 1}.0"
    if kinds:
        return f"{major}.{minor}.{patch + 1}"
    return current
