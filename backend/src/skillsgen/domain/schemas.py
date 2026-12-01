"""Pydantic schemas shared by REST API, MCP tools and LLM structured outputs."""

from typing import Any, Literal

from pydantic import BaseModel, Field

from skillsgen.domain.models import Section, SkillStatus, SkillType

Operator = Literal["eq", "ne", "gt", "gte", "lt", "lte", "in", "not_in", "contains", "exists"]


class Condition(BaseModel):
    """A structured, machine-evaluable condition (leaf or boolean group)."""

    field: str | None = None
    op: Operator | None = None
    value: Any = None
    all: list["Condition"] | None = None
    any: list["Condition"] | None = None
    not_: "Condition | None" = Field(default=None, alias="not")

    model_config = {"populate_by_name": True}


class RuleStructure(BaseModel):
    """Structured form of a rule element: IF condition THEN outcome."""

    condition: Condition
    outcome: str
    required_facts: list[str] = Field(default_factory=list)


class SourceRef(BaseModel):
    document_code: str
    version: str
    locator: str

    def short(self) -> str:
        return f"{self.document_code}{self.locator}"


class Element(BaseModel):
    key: str
    section: Section
    kind: str = "item"
    text: str
    structured: dict[str, Any] | None = None
    locked: bool = False
    confidence: float = 0.0
    sources: list[SourceRef] = Field(default_factory=list)


class NodeRef(BaseModel):
    code: str
    name: str
    path: str


class SkillDocument(BaseModel):
    """Full structured view of one skill version. The SKILL.md is rendered from this."""

    code: str
    name: str
    title: str
    type: SkillType
    status: SkillStatus
    version: str
    owner: str = ""
    trigger_description: str
    confidence: float = 0.0
    primary_node: NodeRef
    secondary_nodes: list[NodeRef] = Field(default_factory=list)
    methodology_version: str
    elements: list[Element] = Field(default_factory=list)
    resources: list[str] = Field(default_factory=list)

    def section(self, section: Section) -> list[Element]:
        return [e for e in self.elements if e.section == section]


class SkillCard(BaseModel):
    """Short result returned by find_skills: enough for an agent to choose."""

    code: str
    name: str
    trigger_description: str
    node_path: str
    type: SkillType
    version: str
    score: float
    why_matched: str = ""
