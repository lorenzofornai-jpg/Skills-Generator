from functools import lru_cache
from pathlib import Path
from typing import Any

import yaml
from pydantic import BaseModel, Field

from skillsgen.domain.models import Section, SkillType


class SectionSpec(BaseModel):
    id: Section
    heading: str
    numbered: bool = False


class SkillSpec(BaseModel):
    sections: list[SectionSpec]
    required_sections: dict[SkillType, list[Section]]
    granularity: dict[str, int] = Field(default_factory=dict)
    render: dict[str, bool] = Field(default_factory=dict)


class McpSpec(BaseModel):
    server_instructions: str
    tools: dict[str, str]
    platform_defaults: dict[str, list[str]] = Field(default_factory=dict)
    prompts: dict[str, str] = Field(default_factory=dict)

    def default_tools(self, platform: str) -> list[str]:
        return (
            self.platform_defaults.get(platform) or self.platform_defaults.get("default") or list(self.tools)
        )


class Methodology(BaseModel):
    version: str
    language: str = "it"
    skill: SkillSpec
    sources: dict[str, dict[str, int]]
    ingestion: dict[str, Any] = Field(default_factory=dict)
    extraction: dict[str, Any] = Field(default_factory=dict)
    composition: dict[str, Any] = Field(default_factory=dict)
    reconciliation: dict[str, Any]
    versioning: dict[str, list[str]]
    taxonomy: dict[str, Any]
    search: dict[str, Any]
    models: dict[str, str]
    mcp: McpSpec
    prompts: dict[str, str]
    best_practices: dict[str, Any] = Field(default_factory=dict)
    platform_prompts: dict[str, Any] = Field(default_factory=dict)
    base_dir: Path | None = None

    def prompt(self, name: str) -> str:
        if self.base_dir is None:
            raise RuntimeError("Methodology loaded without base_dir: prompts unavailable")
        return (self.base_dir / self.prompts[name]).read_text(encoding="utf-8")

    def tool_description(self, tool: str) -> str:
        return self.mcp.tools[tool].strip()


def load_methodology(directory: Path) -> Methodology:
    data = yaml.safe_load((directory / "methodology.yaml").read_text(encoding="utf-8"))
    return Methodology.model_validate({**data, "base_dir": directory})


@lru_cache
def default_methodology() -> Methodology:
    from skillsgen.core.config import get_settings

    return load_methodology(get_settings().methodology_dir)
