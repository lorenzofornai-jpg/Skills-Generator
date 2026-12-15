"""In-memory SkillStore for unit tests: lexical scoring with rapidfuzz, no database."""

from datetime import datetime
from typing import Any

from rapidfuzz import fuzz

from skillsgen.domain.schemas import NodeRef, SkillCard, SkillDocument


class InMemorySkillStore:
    no_match_threshold = 0.35

    def __init__(self, docs: list[SkillDocument], nodes: dict[str | None, list[NodeRef]] | None = None):
        self.docs = {d.code: d for d in docs}
        self.nodes = nodes or {}
        self.outcomes: list[tuple[str, str, str]] = []

    def search(self, query: str, *, top_k: int, node_code: str | None = None) -> list[SkillCard]:
        cards = []
        for d in self.docs.values():
            if node_code and not d.primary_node.path.startswith(node_code):
                continue
            score = fuzz.token_set_ratio(query.lower(), f"{d.title} {d.trigger_description}".lower()) / 100
            cards.append(
                SkillCard(
                    code=d.code,
                    name=d.name,
                    trigger_description=d.trigger_description,
                    node_path=d.primary_node.path,
                    type=d.type,
                    version=d.version,
                    score=score,
                )
            )
        return sorted(cards, key=lambda c: c.score, reverse=True)[:top_k]

    def get(
        self, code: str, version: str | None = None, *, for_validation: bool = False
    ) -> SkillDocument | None:
        return self.docs.get(code)

    def children(self, node_code: str | None) -> list[NodeRef]:
        return self.nodes.get(node_code, [])

    def changed_since(self, since: datetime) -> list[SkillCard]:
        return []

    def resource(self, code: str, name: str) -> str | None:
        return None

    def resolve_term(self, term: str, limit: int = 5) -> list[dict[str, Any]]:
        return []

    def process_context(self, code: str) -> dict[str, Any] | None:
        doc = self.docs.get(code)
        return {"skill": code, "node": doc.primary_node.model_dump()} if doc else None

    def sources(
        self, code: str, keys: list[str] | None = None, excerpt_chars: int = 400
    ) -> list[dict[str, Any]] | None:
        doc = self.docs.get(code)
        if doc is None:
            return None
        return [
            {"element": e.key, **s.model_dump()}
            for e in doc.elements
            for s in e.sources
            if not keys or e.key in keys
        ]

    def record_outcome(self, code: str, version: str, outcome: str, missing_info: str, notes: str) -> bool:
        self.outcomes.append((code, version, outcome))
        return code in self.docs
