"""Decision matrix: from a match classification to a proposed operation (docs/architecture.md)."""

from dataclasses import dataclass
from enum import StrEnum

from skillsgen.changesets.operations import OpType
from skillsgen.domain.models import Decision, Risk
from skillsgen.methodology import Methodology


class MatchClass(StrEnum):
    IDENTICAL = "identical"
    REWORDED = "reworded"
    MODIFIED = "modified"
    CONTRADICTION = "contradiction"
    NEW = "new"
    OBSOLETE = "obsolete"
    SOURCE_REMOVED = "source_removed"


@dataclass(frozen=True)
class MatchOutcome:
    match_class: MatchClass
    element_kind: str  # step | rule | threshold | control | role | item ...
    locked: bool
    confidence: float
    other_sources_support: bool = False  # for SOURCE_REMOVED


@dataclass(frozen=True)
class ProposedOp:
    op_type: OpType | None  # None = nothing to do
    risk: Risk
    decision: Decision


def decide(outcome: MatchOutcome, methodology: Methodology) -> ProposedOp:
    rec = methodology.reconciliation
    high_risk_kinds: list[str] = rec.get("high_risk_kinds", [])
    auto_low = bool(rec.get("auto_approve_low_risk", False))
    risk = Risk.HIGH if outcome.element_kind in high_risk_kinds else Risk.LOW

    def low(op: OpType) -> ProposedOp:
        return ProposedOp(op, Risk.LOW, Decision.AUTO_APPROVED if auto_low else Decision.PENDING)

    def pending(op: OpType, r: Risk = risk) -> ProposedOp:
        return ProposedOp(op, r, Decision.PENDING)

    match outcome.match_class:
        case MatchClass.IDENTICAL | MatchClass.REWORDED:
            # text of the existing element is kept; only the source pointer moves to the new version
            return low(OpType.UPDATE_ELEMENT_SOURCE)
        case MatchClass.MODIFIED:
            if outcome.locked:
                return pending(OpType.SUGGEST_ELEMENT_CHANGE)
            return pending(OpType.UPDATE_ELEMENT)
        case MatchClass.CONTRADICTION:
            return pending(OpType.FLAG_CONFLICT, Risk.HIGH)
        case MatchClass.OBSOLETE:
            return pending(OpType.SUGGEST_ELEMENT_CHANGE if outcome.locked else OpType.DEPRECATE_ELEMENT)
        case MatchClass.SOURCE_REMOVED:
            if outcome.other_sources_support:
                return ProposedOp(None, Risk.LOW, Decision.AUTO_APPROVED)
            return pending(OpType.SUGGEST_ELEMENT_CHANGE if outcome.locked else OpType.DEPRECATE_ELEMENT)
        case MatchClass.NEW:
            return pending(OpType.ADD_ELEMENT)
    raise ValueError(f"Unhandled match class: {outcome.match_class}")
