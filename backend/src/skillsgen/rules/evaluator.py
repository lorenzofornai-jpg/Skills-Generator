"""Deterministic evaluation of structured rule conditions against case facts.

Three-valued logic: a condition is True, False, or None (unknown: a required fact is missing).
Rules without a structured form are returned as `needs_judgment` for the agent to evaluate.
"""

from enum import StrEnum
from typing import Any

from pydantic import BaseModel, ValidationError

from skillsgen.domain.models import Section
from skillsgen.domain.schemas import Condition, Element, RuleStructure


class RuleStatus(StrEnum):
    APPLIES = "applies"
    NOT_APPLICABLE = "not_applicable"
    MISSING_FACTS = "missing_facts"
    NEEDS_JUDGMENT = "needs_judgment"


class RuleResult(BaseModel):
    key: str
    text: str
    status: RuleStatus
    outcome: str | None = None
    missing_facts: list[str] = []


def _get(facts: dict[str, Any], path: str) -> tuple[bool, Any]:
    cur: Any = facts
    for part in path.split("."):
        if not isinstance(cur, dict) or part not in cur:
            return False, None
        cur = cur[part]
    return True, cur


def _leaf(cond: Condition, facts: dict[str, Any], missing: set[str]) -> bool | None:
    assert cond.field is not None and cond.op is not None
    found, val = _get(facts, cond.field)
    if cond.op == "exists":
        return found == bool(cond.value if cond.value is not None else True)
    if not found:
        missing.add(cond.field)
        return None
    target: Any = cond.value
    try:
        match cond.op:
            case "eq":
                return bool(val == target)
            case "ne":
                return bool(val != target)
            case "gt":
                return bool(val > target)
            case "gte":
                return bool(val >= target)
            case "lt":
                return bool(val < target)
            case "lte":
                return bool(val <= target)
            case "in":
                return val in target
            case "not_in":
                return val not in target
            case "contains":
                return target in val
    except TypeError:
        return None
    return None


def evaluate(cond: Condition, facts: dict[str, Any], missing: set[str] | None = None) -> bool | None:
    missing = missing if missing is not None else set()
    if cond.all is not None:
        results = [evaluate(c, facts, missing) for c in cond.all]
        if any(r is False for r in results):
            return False
        return None if any(r is None for r in results) else True
    if cond.any is not None:
        results = [evaluate(c, facts, missing) for c in cond.any]
        if any(r is True for r in results):
            return True
        return None if any(r is None for r in results) else False
    if cond.not_ is not None:
        r = evaluate(cond.not_, facts, missing)
        return None if r is None else not r
    return _leaf(cond, facts, missing)


def applicable_rules(elements: list[Element], facts: dict[str, Any]) -> list[RuleResult]:
    results: list[RuleResult] = []
    for el in elements:
        if el.section is not Section.RULES:
            continue
        try:
            rule = RuleStructure.model_validate(el.structured) if el.structured else None
        except ValidationError:
            rule = None
        if rule is None:
            results.append(RuleResult(key=el.key, text=el.text, status=RuleStatus.NEEDS_JUDGMENT))
            continue
        missing: set[str] = set()
        verdict = evaluate(rule.condition, facts, missing)
        if verdict is True:
            results.append(
                RuleResult(key=el.key, text=el.text, status=RuleStatus.APPLIES, outcome=rule.outcome)
            )
        elif verdict is False:
            results.append(RuleResult(key=el.key, text=el.text, status=RuleStatus.NOT_APPLICABLE))
        else:
            results.append(
                RuleResult(
                    key=el.key,
                    text=el.text,
                    status=RuleStatus.MISSING_FACTS,
                    missing_facts=sorted(missing),
                )
            )
    return results
