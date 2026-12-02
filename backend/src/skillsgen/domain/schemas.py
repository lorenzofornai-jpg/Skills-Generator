"""Pydantic schemas shared by REST API, MCP tools and LLM structured outputs."""

from typing import Any, Literal

from pydantic import BaseModel, Field

from skillsgen.domain.models import Section, SkillStatus, SkillType

Operator = Literal["eq", "ne", "gt", "gte", "lt", "lte", "in", "not_in", "contains", "exists"]


class Condition(BaseModel):
    """A structured, machine-evaluable condition (leaf or boolean group)."""

    field: str | None = None
    op: Operator | None = None
    # typed (not Any): strict structured outputs need a JSON type for every field
    value: bool | int | float | str | list[str] | list[float] | None = None
    all: list["Condition"] | None = None
    any: list["Condition"] | None = None
    not_: "Condition | None" = Field(default=None, alias="not")

    model_config = {"populate_by_name": True}


class RuleStructure(BaseModel):
    """Structured form of a rule element: IF condition THEN outcome."""

    condition: Condition
    outcome: str
    required_facts: list[str] = Field(default_factory=list)


ConditionValue = bool | int | float | str | list[str] | list[float] | None


class ConditionClause(BaseModel):
    """Leaf condition used in LLM structured outputs (no recursion)."""

    field: str
    op: Operator
    value: ConditionValue = None


class ExtractedCondition(BaseModel):
    """Non-recursive form of `Condition` for LLM structured outputs.

    The structured-output API rejects self-referencing schemas, so the model gets one level of
    nesting: either a single leaf (field/op/value) or an `all` / `any` group of leaves. Its dump
    is a valid `Condition`.
    """

    field: str | None = None
    op: Operator | None = None
    value: ConditionValue = None
    all: list[ConditionClause] | None = None
    any: list[ConditionClause] | None = None


class ExtractedRule(BaseModel):
    """Non-recursive form of `RuleStructure` for LLM structured outputs."""

    condition: ExtractedCondition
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
    contradicted_by: list[SourceRef] = Field(default_factory=list)  # sources stating something else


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


ElementKind = Literal[
    "step",
    "decision",
    "rule",
    "threshold",
    "control",
    "role",
    "kpi",
    "output",
    "prerequisite",
    "exception",
    "term",
    "item",
]


class ExtractedElement(BaseModel):
    """One operational element extracted from a chunk (LLM structured output)."""

    section: Section
    kind: ElementKind
    text: str = Field(description="Short statement; imperative for steps; in the output language")
    activity: str = Field(
        description="Verb + object of the business activity this element belongs to, e.g. "
        "'Approvare richiesta di acquisto'. Use the same wording for elements of the same activity."
    )
    scope: Literal["activity", "process"] = Field(
        default="activity",
        description="'process' for principles/rules that apply across the whole process (e.g. "
        "segregation of duties), 'activity' otherwise",
    )
    structured: ExtractedRule | None = Field(
        default=None, description="For rules and thresholds: machine-evaluable condition and outcome"
    )
    actors: list[str] = Field(default_factory=list)
    systems: list[str] = Field(default_factory=list)
    business_objects: list[str] = Field(default_factory=list)
    confidence: float = Field(default=0.8, ge=0, le=1)


class ChunkExtraction(BaseModel):
    elements: list[ExtractedElement] = Field(default_factory=list)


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
