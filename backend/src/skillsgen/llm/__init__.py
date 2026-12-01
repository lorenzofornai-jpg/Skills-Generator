"""Provider-agnostic LLM and embedding adapters (Anthropic first; local models for on-premise)."""

from skillsgen.llm.client import AnthropicClient, LLMClient, LLMError
from skillsgen.llm.embeddings import Embedder, HashingEmbedder, build_embedder, cosine
from skillsgen.llm.templates import render_template

__all__ = [
    "AnthropicClient",
    "Embedder",
    "HashingEmbedder",
    "LLMClient",
    "LLMError",
    "build_embedder",
    "cosine",
    "render_template",
]
