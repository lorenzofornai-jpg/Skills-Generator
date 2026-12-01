import yaml

from skillsgen.skills import render_skill_md


def _frontmatter(md: str) -> dict:
    _, fm, _ = md.split("---", 2)
    return yaml.safe_load(fm)


def test_frontmatter_is_agent_skills_compatible(invoice_skill, methodology):
    fm = _frontmatter(render_skill_md(invoice_skill, methodology))
    assert fm["name"] == "approvazione-fattura-passiva"
    assert fm["description"].startswith("Usa questa skill")
    assert fm["metadata"]["skill_id"] == "SK-0142"
    assert fm["metadata"]["node"] == "P-FIN-03.02.04"


def test_sections_follow_methodology_order_and_numbering(invoice_skill, methodology):
    md = render_skill_md(invoice_skill, methodology)
    assert md.index("## Scopo e perimetro") < md.index("## Procedura") < md.index("## Regole e vincoli")
    assert "1. Verifica corrispondenza" in md
    assert "2. Registra l'approvazione" in md
    assert "- R1: Oltre 50.000 €" in md
    assert "- references/checklist-verifica.md" in md


def test_citations_and_lock_marker(invoice_skill, methodology):
    md = render_skill_md(invoice_skill, methodology)
    assert "[src:POL-07§2] ⚑locked" in md
    stripped = render_skill_md(invoice_skill, methodology, citations=False)
    assert "[src:" not in stripped


def test_partial_sections(invoice_skill, methodology):
    md = render_skill_md(invoice_skill, methodology, sections=["rules"])
    assert "## Regole e vincoli" in md
    assert "## Procedura" not in md
