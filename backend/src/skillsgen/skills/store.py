"""Read interface used by MCP tools and REST API. The Postgres implementation lives in `search/`."""

from datetime import datetime
from typing import Protocol

from skillsgen.domain.schemas import NodeRef, SkillCard, SkillDocument


class SkillStore(Protocol):
    def search(self, query: str, *, top_k: int, node_code: str | None = None) -> list[SkillCard]: ...

    def get(self, code: str, version: str | None = None) -> SkillDocument | None: ...

    def children(self, node_code: str | None) -> list[NodeRef]: ...

    def changed_since(self, since: datetime) -> list[SkillCard]: ...
