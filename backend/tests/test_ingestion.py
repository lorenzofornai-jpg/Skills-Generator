from skillsgen.domain.models import DocType
from skillsgen.ingestion import ChunkChange, chunk_markdown, diff_chunks, identify_document
from tests.conftest import SAMPLES


def test_identity_from_running_header(methodology):
    text = (SAMPLES / "POL-PROC-001_rev2.0.md").read_text()
    ident = identify_document(text, methodology, filename="POL-PROC-001_rev2.0.md")
    assert (ident.code, ident.version, ident.title) == ("POL-PROC-001", "2.0", "Procurement Policy")
    assert ident.doc_type is DocType.POLICY
    assert len(ident.sha256) == 64


def test_identity_fallbacks(methodology):
    ident = identify_document("# Gestione resi\n\ntesto", methodology, filename="resi.md")
    assert ident.code == ""
    assert ident.title == "Gestione resi"
    assert ident.doc_type is DocType.OTHER
    assert ident.version == "1.0"


def test_chunks_have_section_locators_and_skip_document_control(methodology):
    chunks = chunk_markdown((SAMPLES / "SOP-SUP-001_rev1.2.md").read_text(), methodology)
    by_loc = {c.locator: c for c in chunks}
    assert by_loc["§4.3"].title == "Step 3 – KYC and Compliance Screening"
    assert "World-Check" in by_loc["§4.3"].text
    assert by_loc["§1.1"].skipped and by_loc["§0"].skipped and by_loc["§7"].skipped
    assert not by_loc["§4.1"].skipped
    assert by_loc["§4.3"].heading_path == ["Procedure", "Step 3 – KYC and Compliance Screening"]


def test_unnumbered_subheadings_get_parent_locator(methodology):
    text = (
        "# 3. Roles\n\n## 3.2 Key Roles\n\n### Buyer\n\nRuns sourcing.\n\n### AP Clerk\n\nPosts invoices.\n"
    )
    locs = [c.locator for c in chunk_markdown(text, methodology)]
    assert locs == ["§3.2/Buyer", "§3.2/AP Clerk"]


def test_long_sections_are_split(methodology):
    text = "# 1. Big\n\n" + "\n\n".join("paragraph " * 80 for _ in range(20))
    chunks = chunk_markdown(text, methodology)
    assert len(chunks) > 1
    assert chunks[1].locator == "§1#2"


def test_diff_between_versions(methodology):
    v1 = "# 1. A\n\nalpha\n\n# 2. B\n\nbeta\n\n# 3. C\n\ngamma\n"
    v2 = "# 1. A\n\nalpha\n\n# 2. B\n\nbeta changed\n\n# 4. C\n\ngamma\n\n# 5. D\n\ndelta\n"
    diff = {
        (d.old.locator if d.old else None, d.new.locator if d.new else None): d.change
        for d in diff_chunks(chunk_markdown(v1, methodology), chunk_markdown(v2, methodology))
    }
    assert diff[("§1", "§1")] is ChunkChange.UNCHANGED
    assert diff[("§2", "§2")] is ChunkChange.MODIFIED
    assert diff[("§3", "§4")] is ChunkChange.UNCHANGED  # renumbered, same content
    assert diff[(None, "§5")] is ChunkChange.ADDED
