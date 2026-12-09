"""Embedding helpers shared by semantic cache and providers."""

from __future__ import annotations

import math

from smartroute.shared.constants import CACHE_DEFAULTS

DEFAULT_EMBEDDING_DIMENSIONS = int(CACHE_DEFAULTS["EMBEDDING_DIMENSIONS"])
DEFAULT_OLLAMA_EMBEDDING_MODEL = "nomic-embed-text"


def is_openai_embedding_model(model: str) -> bool:
    return model.startswith("text-embedding")


def fit_embedding_dimensions(
    values: list[float],
    dimensions: int = DEFAULT_EMBEDDING_DIMENSIONS,
) -> list[float]:
    """L2-normalize and pad/truncate to the pgvector column width (1536).

    Zero-padding after normalization keeps cosine similarity among same-backend
    vectors equivalent to the original space; do not mix backends in one workspace.
    """
    if not values:
        raise ValueError("empty embedding")
    if dimensions <= 0:
        raise ValueError("dimensions must be positive")

    norm = math.sqrt(sum(v * v for v in values))
    if norm > 0:
        values = [v / norm for v in values]

    if len(values) == dimensions:
        return values
    if len(values) > dimensions:
        truncated = values[:dimensions]
        n = math.sqrt(sum(v * v for v in truncated))
        return [v / n for v in truncated] if n > 0 else truncated
    return values + [0.0] * (dimensions - len(values))
