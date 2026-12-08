"""Pluggable embedding providers: deterministic offline test embedder + optional Gemini adapter."""

from __future__ import annotations

import asyncio
import hashlib
import math
import re
from typing import Protocol

from app.core.config import Settings
from app.core.exceptions import ValidationDomainError

_TOKEN_RE = re.compile(r"[a-z0-9]{2,}")


class EmbeddingProvider(Protocol):
    """Protocol for pluggable text embedding providers."""

    provider_key: str
    dimensions: int
    is_deterministic_test: bool

    async def embed_texts(self, texts: list[str]) -> list[list[float]]: ...


class DeterministicHashEmbeddingProvider:
    """Offline deterministic bag-of-tokens/trigrams hashed unit-vector embedder.

    HONEST LIMITATION: This is a deterministic test/offline embedding provider intended
    for lightweight local development (8 GB RAM) and automated testing without downloading
    heavy models or calling paid APIs. It is NOT a production-quality semantic embedding model.
    """

    provider_key = "deterministic_test"
    dimensions = 64
    is_deterministic_test = True

    def _embed_single(self, text: str) -> list[float]:
        vec = [0.0] * self.dimensions
        tokens = _TOKEN_RE.findall(text.lower())
        if not tokens:
            return vec
        features: list[str] = list(tokens)
        for tok in tokens:
            if len(tok) >= 4:
                for idx in range(len(tok) - 2):
                    features.append(f"3g:{tok[idx:idx + 3]}")
        for feat in features:
            digest = hashlib.sha256(feat.encode()).digest()
            bucket = int.from_bytes(digest[:2], "big") % self.dimensions
            sign = 1.0 if (digest[2] & 1) == 0 else -1.0
            vec[bucket] += sign

        norm = math.sqrt(sum(v * v for v in vec))
        if norm > 0.0:
            vec = [round(v / norm, 6) for v in vec]
        return vec

    async def embed_texts(self, texts: list[str]) -> list[list[float]]:
        return [self._embed_single(t) for t in texts]


class GeminiEmbeddingProvider:
    """Optional real embedding adapter via official `google-genai` SDK.

    Requires an explicit valid GEMINI_API_KEY and is NEVER called automatically in tests.
    """

    provider_key = "gemini"
    dimensions = 768
    is_deterministic_test = False

    def __init__(self, *, api_key: str, model: str = "text-embedding-004") -> None:
        cleaned = api_key.strip()
        if not cleaned or cleaned.startswith("CHANGE_ME"):
            raise ValidationDomainError(
                "Gemini embedding provider requires a valid GEMINI_API_KEY configuration."
            )
        self._api_key = cleaned
        self._model = model

    async def embed_texts(self, texts: list[str]) -> list[list[float]]:
        from google import genai

        def _sync_embed() -> list[list[float]]:
            client = genai.Client(api_key=self._api_key)
            vectors: list[list[float]] = []
            for text in texts:
                resp = client.models.embed_content(model=self._model, contents=text)
                if not resp.embeddings or not resp.embeddings[0].values:
                    raise ValidationDomainError("Gemini embedding API returned no vector values.")
                vectors.append([float(x) for x in resp.embeddings[0].values])
            return vectors

        return await asyncio.to_thread(_sync_embed)


def resolve_embedding_provider(
    provider_name: str | None, settings: Settings
) -> EmbeddingProvider:
    """Explicitly resolve an embedding provider without silent fallbacks."""
    selected = (provider_name or "deterministic_test").strip().lower()
    if selected == "deterministic_test":
        return DeterministicHashEmbeddingProvider()
    if selected == "gemini":
        return GeminiEmbeddingProvider(
            api_key=settings.gemini_api_key,
            model=settings.gemini_embedding_model,
        )
    raise ValidationDomainError(
        f"Unsupported embedding provider '{selected}'. Allowed: deterministic_test, gemini."
    )
