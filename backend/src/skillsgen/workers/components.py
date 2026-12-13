"""Choose extractor, metadata writer and adjudicator from the configured language model (Claude or Ollama),
or a golden extraction (evals, demos) with the heuristic adjudicator when no model is configured."""

from dataclasses import dataclass, field
from pathlib import Path

from skillsgen.extraction import Extractor, GoldenExtractor, LLMExtractor
from skillsgen.llmconfig import LlmConfig, build_llm_client, env_llm_config
from skillsgen.methodology import Methodology
from skillsgen.reconciliation import Adjudicator, HeuristicAdjudicator, LLMAdjudicator
from skillsgen.skills import llm_meta_writer, mapping_meta_writer
from skillsgen.skills.composer import MetaWriter
from skillsgen.taxonomy import HeuristicPlanner, LLMPlanner, TaxonomyPlanner


class NoExtractorError(RuntimeError):
    pass


@dataclass
class Components:
    extractor: Extractor
    meta_writer: MetaWriter | None
    adjudicator: Adjudicator
    llm_label: str = ""  # "Claude", "Ollama (model)"; empty for a golden extraction
    planner: TaxonomyPlanner = field(default_factory=HeuristicPlanner)


def build_components(m: Methodology, golden: Path | None = None, llm: LlmConfig | None = None) -> Components:
    cfg = llm or env_llm_config()
    client = build_llm_client(cfg)
    adjudicator: Adjudicator = LLMAdjudicator(client, m) if client else HeuristicAdjudicator(m)
    if golden is not None:
        g = GoldenExtractor(golden)
        planner: TaxonomyPlanner = LLMPlanner(client, m) if client else HeuristicPlanner()
        return Components(g, mapping_meta_writer(g.metadata), adjudicator, planner=planner)
    if client is None:
        what = "scegli il modello Ollama" if cfg.provider == "ollama" else "inserisci la chiave API di Claude"
        raise NoExtractorError(
            f"Nessun modello linguistico configurato: nella pagina Impostazioni {what}, "
            "oppure usa un'estrazione di riferimento (golden YAML)."
        )
    return Components(
        LLMExtractor(client, m), llm_meta_writer(client, m), adjudicator, cfg.label, LLMPlanner(client, m)
    )
