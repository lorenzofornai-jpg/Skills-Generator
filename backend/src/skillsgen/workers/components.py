"""Choose extractor, metadata writer and adjudicator: Claude when an API key is configured, otherwise a
golden extraction (evals, demos) with the heuristic adjudicator."""

from dataclasses import dataclass
from pathlib import Path

from skillsgen.core.config import get_settings
from skillsgen.extraction import Extractor, GoldenExtractor, LLMExtractor
from skillsgen.methodology import Methodology
from skillsgen.reconciliation import Adjudicator, HeuristicAdjudicator, LLMAdjudicator
from skillsgen.skills import llm_meta_writer, mapping_meta_writer
from skillsgen.skills.composer import MetaWriter


class NoExtractorError(RuntimeError):
    pass


@dataclass
class Components:
    extractor: Extractor
    meta_writer: MetaWriter | None
    adjudicator: Adjudicator


def build_components(m: Methodology, golden: Path | None = None) -> Components:
    key = get_settings().anthropic_api_key
    client = None
    if key:
        from skillsgen.llm import AnthropicClient

        client = AnthropicClient(key)
    adjudicator: Adjudicator = LLMAdjudicator(client, m) if client else HeuristicAdjudicator(m)
    if golden is not None:
        g = GoldenExtractor(golden)
        return Components(g, mapping_meta_writer(g.metadata), adjudicator)
    if client is None:
        raise NoExtractorError(
            "Nessun estrattore disponibile: configura SKILLSGEN_ANTHROPIC_API_KEY "
            "oppure usa un'estrazione di riferimento (golden YAML)."
        )
    return Components(LLMExtractor(client, m), llm_meta_writer(client, m), adjudicator)
