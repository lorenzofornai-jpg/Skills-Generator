"""Command line: `skillsgen ingest FILE`, `skillsgen approve CHANGESET_ID`, `skillsgen export OUT.zip`."""

import argparse
import sys
import uuid
from pathlib import Path

from skillsgen.core.config import get_settings
from skillsgen.extraction import Extractor, GoldenExtractor, LLMExtractor
from skillsgen.ingestion import to_markdown
from skillsgen.methodology import Methodology, default_methodology
from skillsgen.skills import draft_document, llm_meta_writer, mapping_meta_writer, render_skill_md
from skillsgen.skills.composer import MetaWriter

DEFAULT_TENANT = uuid.UUID("00000000-0000-0000-0000-000000000001")


def _extractor(args: argparse.Namespace, m: Methodology) -> tuple[Extractor, MetaWriter | None]:
    if args.golden:
        golden = GoldenExtractor(Path(args.golden))
        return golden, mapping_meta_writer(golden.metadata)
    key = get_settings().anthropic_api_key
    if not key:
        sys.exit("No extractor: set SKILLSGEN_ANTHROPIC_API_KEY or pass --golden FILE")
    from skillsgen.llm import AnthropicClient

    client = AnthropicClient(key)
    return LLMExtractor(client, m), llm_meta_writer(client, m)


def cmd_ingest(args: argparse.Namespace) -> None:
    from skillsgen.workers.pipeline import dry_run, ingest

    m = default_methodology()
    path = Path(args.file)
    text = to_markdown(path)
    extractor, meta_writer = _extractor(args, m)

    if args.dry_run:
        run = dry_run(text, path.name, extractor, m, meta_writer)
        print(f"{run.identity.code} v{run.identity.version} · {run.identity.title} ({run.identity.doc_type})")
        print(f"{len(run.chunks)} brani, {sum(not c.skipped for c in run.chunks)} operativi")
        print(run.changeset.summary)
        out = Path(args.out) if args.out else None
        if out:
            out.mkdir(parents=True, exist_ok=True)
        for skill in run.composition.skills:
            n = len(skill.elements)
            warn = f"  ⚠ {'; '.join(skill.warnings)}" if skill.warnings else ""
            print(f"  [{skill.type.value:<10}] {skill.title} — {n} elementi{warn}")
            if out:
                doc = draft_document(skill, m.version, run.composition.process_title)
                (out / f"{skill.name}.md").write_text(render_skill_md(doc, m), encoding="utf-8")
        if out:
            print(f"SKILL.md scritti in {out}")
        return

    from skillsgen.core.db import tenant_session

    tenant = uuid.UUID(args.tenant)
    with tenant_session(tenant) as session:
        result = ingest(session, tenant, text, path.name, extractor, m, meta_writer)
        if result.changeset is None:
            print("Versione già caricata: nessuna modifica.")
            return
        print(result.changeset.summary)
        print(f"Changeset {result.changeset.id} in revisione ({result.extracted_chunks} brani estratti)")
        if args.approve:
            from skillsgen.changesets import apply_changeset

            applied = apply_changeset(session, result.changeset, m, approve_all=True)
            print(f"Applicate {applied.applied} operazioni. Nuove: {', '.join(applied.created_skills)}")
            if applied.updated_skills:
                print(f"Aggiornate: {', '.join(applied.updated_skills)}")


def cmd_approve(args: argparse.Namespace) -> None:
    from skillsgen.changesets import apply_changeset
    from skillsgen.core.db import tenant_session
    from skillsgen.domain.models import Changeset

    m = default_methodology()
    tenant = uuid.UUID(args.tenant)
    with tenant_session(tenant) as session:
        cs = session.get(Changeset, uuid.UUID(args.changeset_id))
        if cs is None:
            sys.exit("Changeset non trovato")
        res = apply_changeset(session, cs, m, approve_all=True)
        print(f"Applicate {res.applied} operazioni; nuove skills: {', '.join(res.created_skills) or '-'}")


def cmd_export(args: argparse.Namespace) -> None:
    from sqlalchemy import select

    from skillsgen.core.db import tenant_session
    from skillsgen.domain.models import Skill, SkillStatus
    from skillsgen.skills.export import export_zip
    from skillsgen.skills.repository import load_skill_document

    m = default_methodology()
    with tenant_session(uuid.UUID(args.tenant)) as session:
        skills = session.scalars(
            select(Skill).where(Skill.status == SkillStatus.PUBLISHED).order_by(Skill.code)
        ).all()
        docs = [load_skill_document(session, sk) for sk in skills]
    Path(args.out).write_bytes(export_zip(docs, m, citations=not args.no_citations))
    print(f"{len(docs)} skills esportate in {args.out}")


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="skillsgen")
    sub = parser.add_subparsers(required=True)

    p = sub.add_parser("ingest", help="Carica un documento e propone tassonomia e skills")
    p.add_argument("file")
    p.add_argument("--tenant", default=str(DEFAULT_TENANT))
    p.add_argument("--golden", help="Estrazione di riferimento YAML al posto dell'LLM")
    p.add_argument("--dry-run", action="store_true", help="Nessun database: mostra la proposta")
    p.add_argument("--out", help="Con --dry-run: cartella dove scrivere i SKILL.md")
    p.add_argument("--approve", action="store_true", help="Approva e applica subito il changeset")
    p.set_defaults(func=cmd_ingest)

    a = sub.add_parser("approve", help="Approva e applica un changeset")
    a.add_argument("changeset_id")
    a.add_argument("--tenant", default=str(DEFAULT_TENANT))
    a.set_defaults(func=cmd_approve)

    e = sub.add_parser("export", help="Esporta le skills pubblicate in formato Agent Skills (zip)")
    e.add_argument("out")
    e.add_argument("--tenant", default=str(DEFAULT_TENANT))
    e.add_argument("--no-citations", action="store_true", help="Rimuove i riferimenti [src:...]")
    e.set_defaults(func=cmd_export)

    args = parser.parse_args(argv)
    args.func(args)


if __name__ == "__main__":
    main()
