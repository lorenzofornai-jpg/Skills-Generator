"""In-memory SkillStore for unit tests: lexical scoring with rapidfuzz, no database."""

from datetime import datetime

from rapidfuzz import fuzz

from skillsgen.domain.schemas import NodeRef, SkillCard, SkillDocument


class InMemorySkillStore:
    def __init__(self, docs: list[SkillDocument], nodes: dict[str | None, list[NodeRef]] | None = None):
        self.docs = {d.code: d for d in docs}
        self.nodes = nodes or {}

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

    def get(self, code: str, version: str | None = None) -> SkillDocument | None:
        return self.docs.get(code)

    def children(self, node_code: str | None) -> list[NodeRef]:
        return self.nodes.get(node_code, [])

    def changed_since(self, since: datetime) -> list[SkillCard]:
        return []
