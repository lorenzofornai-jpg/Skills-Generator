from skillsgen.rules import RuleStatus, applicable_rules


def _by_key(results):
    return {r.key: r for r in results}


def test_rules_apply_with_complete_facts(invoice_skill):
    res = _by_key(applicable_rules(invoice_skill.elements, {"importo": 62000, "fornitore": {"estero": True}}))
    assert res["R1"].status is RuleStatus.APPLIES
    assert res["R1"].outcome == "Richiedi approvazione CFO"
    assert res["R2"].status is RuleStatus.APPLIES
    assert res["R3"].status is RuleStatus.NEEDS_JUDGMENT


def test_false_branch_wins_over_missing_fact(invoice_skill):
    res = _by_key(applicable_rules(invoice_skill.elements, {"importo": 5000}))
    assert res["R1"].status is RuleStatus.NOT_APPLICABLE
    # importo <= 10000 makes the `all` false even though fornitore.estero is unknown
    assert res["R2"].status is RuleStatus.NOT_APPLICABLE


def test_missing_facts_reported(invoice_skill):
    res = _by_key(applicable_rules(invoice_skill.elements, {"importo": 20000}))
    assert res["R2"].status is RuleStatus.MISSING_FACTS
    assert res["R2"].missing_facts == ["fornitore.estero"]
