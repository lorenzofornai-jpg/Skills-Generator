import os

# Existing API tests sign with the X-User header; tests of the login set "local" themselves.
os.environ.setdefault("SKILLSGEN_AUTH_MODE", "off")

from pathlib import Path

import pytest

from skillsgen.domain.models import Section, SkillStatus, SkillType
from skillsgen.domain.schemas import Element, NodeRef, SkillDocument, SourceRef
from skillsgen.methodology import Methodology, load_methodology

REPO_ROOT = Path(__file__).resolve().parents[2]
SAMPLES = REPO_ROOT / "samples" / "documents"
GOLDEN = REPO_ROOT / "evals" / "extraction" / "golden"


@pytest.fixture(scope="session")
def methodology() -> Methodology:
    return load_methodology(REPO_ROOT / "methodology")


@pytest.fixture
def invoice_skill() -> SkillDocument:
    src = SourceRef(document_code="POL-07", version="2", locator="§2")
    return SkillDocument(
        code="SK-0142",
        name="approvazione-fattura-passiva",
        title="Approvazione fattura passiva",
        type=SkillType.PROCEDURAL,
        status=SkillStatus.PUBLISHED,
        version="3.2.0",
        owner="Amministrazione Passiva",
        trigger_description="Usa questa skill quando devi verificare e approvare una fattura fornitore "
        "prima del pagamento.",
        confidence=0.91,
        primary_node=NodeRef(code="P-FIN-03.02.04", name="Approvare fattura", path="FIN.03.02.04"),
        methodology_version="1.0.0",
        elements=[
            Element(key="SC1", section=Section.SCOPE, text="Copre le fatture con ordine d'acquisto."),
            Element(
                key="S1",
                section=Section.PROCEDURE,
                kind="step",
                text="Verifica corrispondenza tra fattura, ordine ed entrata merce",
                sources=[SourceRef(document_code="D12", version="4", locator="§4")],
            ),
            Element(key="S2", section=Section.PROCEDURE, kind="step", text="Registra l'approvazione"),
            Element(
                key="R1",
                section=Section.RULES,
                kind="rule",
                text="Oltre 50.000 € serve l'approvazione del CFO",
                locked=True,
                sources=[src],
                structured={
                    "condition": {"field": "importo", "op": "gt", "value": 50000},
                    "outcome": "Richiedi approvazione CFO",
                },
            ),
            Element(
                key="R2",
                section=Section.RULES,
                kind="rule",
                text="Fornitori esteri sopra 10.000 € richiedono verifica fiscale",
                structured={
                    "condition": {
                        "all": [
                            {"field": "fornitore.estero", "op": "eq", "value": True},
                            {"field": "importo", "op": "gt", "value": 10000},
                        ]
                    },
                    "outcome": "Avvia verifica fiscale",
                },
            ),
            Element(
                key="R3",
                section=Section.RULES,
                kind="rule",
                text="Chi registra la fattura non può approvarla",
            ),
        ],
        resources=["references/checklist-verifica.md"],
    )
