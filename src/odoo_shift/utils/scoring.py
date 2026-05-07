"""Scoring utilities for heuristic matching."""

from __future__ import annotations


def weighted_score(scores: dict[str, float], weights: dict[str, float]) -> float:
    """Compute a weighted score from signal scores and weights.

    Weights are normalized dynamically so missing signals don't penalize unfairly.
    """
    total_weight = sum(weights.values())
    if total_weight == 0:
        return 0.0
    return sum(
        scores.get(key, 0.0) * (weights[key] / total_weight)
        for key in weights
    )


def confidence_label(score: float, high: float = 0.70, medium: float = 0.50) -> str:
    """Return a human-readable confidence label."""
    if score >= high:
        return "high"
    if score >= medium:
        return "medium"
    if score >= 0.30:
        return "low"
    return "none"
