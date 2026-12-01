from skillsgen.changesets import OpType
from skillsgen.domain.models import Decision, Risk
from skillsgen.reconciliation import MatchClass, MatchOutcome, decide
from skillsgen.skills.versioning import next_version


def test_modified_locked_rule_becomes_suggestion(methodology):
    op = decide(MatchOutcome(MatchClass.MODIFIED, "rule", locked=True, confidence=0.9), methodology)
    assert op.op_type is OpType.SUGGEST_ELEMENT_CHANGE
    assert op.risk is Risk.HIGH
    assert op.decision is Decision.PENDING


def test_modified_free_step_is_update(methodology):
    op = decide(MatchOutcome(MatchClass.MODIFIED, "step", locked=False, confidence=0.9), methodology)
    assert op.op_type is OpType.UPDATE_ELEMENT
    assert op.risk is Risk.LOW


def test_reworded_only_moves_source(methodology):
    op = decide(MatchOutcome(MatchClass.REWORDED, "rule", locked=True, confidence=0.95), methodology)
    assert op.op_type is OpType.UPDATE_ELEMENT_SOURCE
    assert op.decision is Decision.PENDING  # auto_approve_low_risk is false by default


def test_removed_source_with_other_support_needs_nothing(methodology):
    outcome = MatchOutcome(MatchClass.SOURCE_REMOVED, "step", False, 1.0, other_sources_support=True)
    assert decide(outcome, methodology).op_type is None


def test_contradiction_is_always_high_risk(methodology):
    op = decide(MatchOutcome(MatchClass.CONTRADICTION, "step", False, 0.8), methodology)
    assert op.op_type is OpType.FLAG_CONFLICT
    assert op.risk is Risk.HIGH


def test_versioning(methodology):
    assert next_version("3.2.1", ["rule"], methodology) == "4.0.0"
    assert next_version("3.2.1", ["step"], methodology) == "3.3.0"
    assert next_version("3.2.1", ["reword"], methodology) == "3.2.2"
    assert next_version("3.2.1", [], methodology) == "3.2.1"
