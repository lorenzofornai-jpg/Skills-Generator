from uuid import uuid4

import pytest

from skillsgen.reconciliation import ElementView, ExistingRef, HeuristicAdjudicator, MatchClass, score
from skillsgen.reconciliation.matching import condition_fields, numbers


def _judge(
    methodology, cand, existing, cand_doc="DOC-B", existing_doc="DOC-A", cs=None, es=None, section="rules"
):
    cv = ElementView(section, "rule", cand, cs, frozenset({cand_doc}))
    ev = ExistingRef(uuid4(), uuid4(), ElementView(section, "rule", existing, es, frozenset({existing_doc})))
    return HeuristicAdjudicator(methodology).judge(cv, ev, score(cv, ev.view))


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("€ 1.000", {1000.0}),
        ("1,000 units", {1000.0}),
        ("2,5%", {2.5}),
        ("20.000,50", {20000.5}),
        ("10 e 20", {10, 20}),
    ],
)
def test_numbers_are_normalized(raw, expected):
    assert numbers(raw) == expected


def test_condition_fields_walk_groups():
    cond = {
        "condition": {"all": [{"field": "a", "op": "gt", "value": 1}, {"any": [{"field": "b", "value": 2}]}]}
    }
    assert condition_fields(cond) == {"a": [1], "b": [2]}


def test_identical_and_reworded(methodology):
    same = "Compilare il modulo New Supplier Request in Coupa e inviarlo al Vendor Master team."
    assert _judge(methodology, same, same).match_class is MatchClass.IDENTICAL
    j = _judge(
        methodology,
        "Inviare al Vendor Master team il modulo New Supplier Request compilato in Coupa.",
        same,
    )
    assert j.match_class in (MatchClass.REWORDED, MatchClass.IDENTICAL)


def test_value_change_same_document_is_modification(methodology):
    j = _judge(
        methodology,
        "Sollecito automatico dopo 7 giorni lavorativi, chiusura dopo 20.",
        "Sollecito automatico dopo 5 giorni lavorativi, chiusura dopo 20.",
        cand_doc="SOP-SUP-001",
        existing_doc="SOP-SUP-001",
    )
    assert j.match_class is MatchClass.MODIFIED


def test_structured_value_change_other_document_is_conflict(methodology):
    j = _judge(
        methodology,
        "Punteggio ESG sotto 50: attivazione non consentita.",
        "Punteggio ESG sotto 40: attivazione non consentita.",
        cs={"condition": {"field": "esg_score", "op": "lt", "value": 50}},
        es={"condition": {"field": "esg_score", "op": "lt", "value": 40}},
    )
    assert j.match_class is MatchClass.CONTRADICTION
    assert j.changed_fields == ["esg_score"]


def test_omitted_detail_is_not_a_conflict(methodology):
    j = _judge(
        methodology,
        "Oltre € 100.000: gara formale con commissione di valutazione e firma del CFO.",
        "Oltre € 100.000: gara formale su Coupa con almeno 3 fornitori, commissione di valutazione e firma del CFO.",
    )
    assert j.match_class is not MatchClass.CONTRADICTION


def test_richer_text_from_another_source_is_modification(methodology):
    j = _judge(
        methodology,
        "Il fornitore carica: visura camerale emessa da non più di 6 mesi, certificato IVA, certificazioni ISO, "
        "coordinate bancarie su carta intestata, consenso GDPR, questionario ESG e Codice di Condotta.",
        "Il fornitore carica: visura, certificato IVA, certificazioni ISO, coordinate bancarie, consenso GDPR, "
        "questionario ESG.",
        section="procedure",
    )
    assert j.match_class is MatchClass.MODIFIED


def test_unrelated_is_new(methodology):
    j = _judge(
        methodology, "Creare l'anagrafica in SAP con stato Pending.", "Ricevere la notifica del workflow."
    )
    assert j.match_class is MatchClass.NEW
