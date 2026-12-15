"""Read interface used by MCP tools and REST API. The Postgres implementation lives in `search/`."""

from datetime import datetime
from typing import Any, Protocol

from skillsgen.domain.schemas import NodeRef, SkillCard, SkillDocument


class SkillStore(Protocol):
    @property
    def no_match_threshold(self) -> float: ...

    def search(self, query: str, *, top_k: int, node_code: str | None = None) -> list[SkillCard]: ...

    def get(
        self, code: str, version: str | None = None, *, for_validation: bool = False
    ) -> SkillDocument | None: ...

    def children(self, node_code: str | None) -> list[NodeRef]: ...

    def changed_since(self, since: datetime) -> list[SkillCard]: ...

    def resource(self, code: str, name: str) -> str | None: ...

    def resolve_term(self, term: str, limit: int = 5) -> list[dict[str, Any]]: ...

    def process_context(self, code: str) -> dict[str, Any] | None: ...

    def sources(
        self, code: str, keys: list[str] | None = None, excerpt_chars: int = 400
    ) -> list[dict[str, Any]] | None: ...

    def record_outcome(
        self, code: str, version: str, outcome: str, missing_info: str, notes: str
    ) -> bool: ...
