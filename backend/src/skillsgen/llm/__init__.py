"""Provider-agnostic LLM and embedding adapters (Anthropic first; local models for on-premise)."""

from skillsgen.llm.client import AnthropicClient, LLMClient, LLMError
from skillsgen.llm.embeddings import Embedder, HashingEmbedder, build_embedder, cosine
from skillsgen.llm.ollama import OllamaClient, ollama_models
from skillsgen.llm.templates import render_template

__all__ = [
    "AnthropicClient",
    "Embedder",
    "HashingEmbedder",
    "LLMClient",
    "LLMError",
    "OllamaClient",
    "build_embedder",
    "cosine",
    "ollama_models",
    "render_template",
]
