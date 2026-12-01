"""Element-level reconciliation: matching, classification (adjudicators), decision matrix, conflicts."""

from skillsgen.reconciliation.decision import MatchClass, MatchOutcome, ProposedOp, decide
from skillsgen.reconciliation.matching import (
    Adjudicator,
    ElementView,
    ExistingRef,
    HeuristicAdjudicator,
    Judgement,
    LLMAdjudicator,
    best_match,
    score,
)

__all__ = [
    "Adjudicator",
    "ElementView",
    "ExistingRef",
    "HeuristicAdjudicator",
    "Judgement",
    "LLMAdjudicator",
    "MatchClass",
    "MatchOutcome",
    "ProposedOp",
    "best_match",
    "decide",
    "score",
]
