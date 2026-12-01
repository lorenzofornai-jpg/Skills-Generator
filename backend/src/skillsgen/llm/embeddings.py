"""Embedding providers. All return L2-normalized vectors of `dim` floats (pgvector column size).

- voyage: Voyage AI (recommended with Claude), e.g. voyage-3.5 / voyage-multilingual-2
- openai: text-embedding-3-small/large with `dimensions`
- local: sentence-transformers (e.g. BAAI/bge-m3), for on-premise without external calls
- hashing: deterministic character n-gram hashing, no model and no network (tests, demos, air-gapped
  bootstrap). It captures spelling, not meaning: use a real model in production.
"""

import hashlib
import math
import re
from collections.abc import Sequence
from typing import Any, Literal, Protocol

import httpx

InputType = Literal["document", "query"]


class Embedder(Protocol):
    name: str
    dim: int

    def embed(self, texts: Sequence[str], input_type: InputType = "document") -> list[list[float]]: ...


def _normalize(v: list[float]) -> list[float]:
    norm = math.sqrt(sum(x * x for x in v)) or 1.0
    return [x / norm for x in v]


class HashingEmbedder:
    def __init__(self, dim: int = 1024) -> None:
        self.dim = dim
        self.name = f"hashing-{dim}"

    def _vector(self, text: str) -> list[float]:
        v = [0.0] * self.dim
        words = re.findall(r"\w+", text.lower())
        grams: list[str] = []
        for w in words:
            padded = f" {w} "
            grams += [padded[i : i + 3] for i in range(len(padded) - 2)]
            grams.append("w:" + w)
        for g in grams:
            h = int.from_bytes(hashlib.blake2b(g.encode(), digest_size=8).digest(), "big")
            v[h % self.dim] += 1.0 if (h >> 63) & 1 else -1.0
        return _normalize(v)

    def embed(self, texts: Sequence[str], input_type: InputType = "document") -> list[list[float]]:
        return [self._vector(t) for t in texts]


class VoyageEmbedder:
    url = "https://api.voyageai.com/v1/embeddings"

    def __init__(
        self, api_key: str, model: str = "voyage-3.5", dim: int = 1024, client: httpx.Client | None = None
    ):
        self.api_key, self.model, self.dim = api_key, model, dim
        self.name = f"voyage:{model}"
        self.client = client or httpx.Client(timeout=60)

    def embed(self, texts: Sequence[str], input_type: InputType = "document") -> list[list[float]]:
        out: list[list[float]] = []
        for start in range(0, len(texts), 128):
            body: dict[str, Any] = {
                "input": list(texts[start : start + 128]),
                "model": self.model,
                "input_type": input_type,
                "output_dimension": self.dim,
            }
            r = self.client.post(self.url, json=body, headers={"Authorization": f"Bearer {self.api_key}"})
            r.raise_for_status()
            out += [_normalize(d["embedding"]) for d in sorted(r.json()["data"], key=lambda d: d["index"])]
        return out


class OpenAIEmbedder:
    url = "https://api.openai.com/v1/embeddings"

    def __init__(
        self,
        api_key: str,
        model: str = "text-embedding-3-small",
        dim: int = 1024,
        client: httpx.Client | None = None,
    ):
        self.api_key, self.model, self.dim = api_key, model, dim
        self.name = f"openai:{model}"
        self.client = client or httpx.Client(timeout=60)

    def embed(self, texts: Sequence[str], input_type: InputType = "document") -> list[list[float]]:
        out: list[list[float]] = []
        for start in range(0, len(texts), 256):
            body = {"input": list(texts[start : start + 256]), "model": self.model, "dimensions": self.dim}
            r = self.client.post(self.url, json=body, headers={"Authorization": f"Bearer {self.api_key}"})
            r.raise_for_status()
            out += [_normalize(d["embedding"]) for d in sorted(r.json()["data"], key=lambda d: d["index"])]
        return out


class LocalEmbedder:
    def __init__(self, model: str = "BAAI/bge-m3", dim: int = 1024) -> None:
        from sentence_transformers import SentenceTransformer  # optional extra `ml`

        self.model = SentenceTransformer(model)
        self.dim = dim
        self.name = f"local:{model}"

    def embed(self, texts: Sequence[str], input_type: InputType = "document") -> list[list[float]]:
        vectors = self.model.encode(list(texts), normalize_embeddings=True)
        return [list(map(float, v[: self.dim])) for v in vectors]


def build_embedder(provider: str, *, model: str, dim: int, api_key: str = "") -> Embedder | None:
    match provider:
        case "none" | "":
            return None
        case "hashing":
            return HashingEmbedder(dim)
        case "voyage":
            return VoyageEmbedder(api_key, model, dim)
        case "openai":
            return OpenAIEmbedder(api_key, model, dim)
        case "local":
            return LocalEmbedder(model, dim)
    raise ValueError(f"Unknown embedding provider: {provider}")


def cosine(a: Sequence[float], b: Sequence[float]) -> float:
    return sum(x * y for x, y in zip(a, b, strict=False))
