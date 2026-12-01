"""Provider-agnostic LLM and embedding adapters (Anthropic first; local models for on-premise)."""

from skillsgen.llm.client import AnthropicClient, LLMClient, LLMError
from skillsgen.llm.templates import render_template

__all__ = ["AnthropicClient", "LLMClient", "LLMError", "render_template"]
