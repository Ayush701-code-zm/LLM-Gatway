"""Unit tests for embedding dimension fitting."""

from __future__ import annotations

import math

from smartroute.lib.embeddings import fit_embedding_dimensions


def test_fit_pads_to_1536() -> None:
    raw = [3.0, 4.0]  # norm 5 → [0.6, 0.8]
    out = fit_embedding_dimensions(raw, 1536)
    assert len(out) == 1536
    assert abs(out[0] - 0.6) < 1e-9
    assert abs(out[1] - 0.8) < 1e-9
    assert all(v == 0.0 for v in out[2:])
    assert abs(math.sqrt(sum(v * v for v in out)) - 1.0) < 1e-9


def test_fit_truncates_and_renormalizes() -> None:
    raw = [1.0, 0.0, 0.0, 0.0]
    out = fit_embedding_dimensions(raw, 2)
    assert out == [1.0, 0.0]
