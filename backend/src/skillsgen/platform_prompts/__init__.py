"""Prompts for agentic platforms (Copilot Studio, n8n, Claude): per skill and per agent (MCP profile)."""

from skillsgen.platform_prompts.render import render
from skillsgen.platform_prompts.service import (
    NotFoundError,
    PromptView,
    agent_prompt,
    rule_facts,
    set_agent_prompt,
    set_skill_prompt,
    skill_prompts,
)

__all__ = [
    "NotFoundError",
    "PromptView",
    "agent_prompt",
    "render",
    "rule_facts",
    "set_agent_prompt",
    "set_skill_prompt",
    "skill_prompts",
]
