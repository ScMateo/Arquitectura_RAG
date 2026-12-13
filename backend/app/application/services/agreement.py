"""Inter-annotator agreement helpers for acceptance qrels (HU-09 / §5.4).

The module is pure: it receives paired labels and returns Cohen's kappa. It does
not read files or decide which entities are relevant; the script composes it
with the A1/A2 qrels.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass


@dataclass(frozen=True)
class AgreementResult:
    """Cohen's kappa and the counts that explain it."""

    pairs: int
    observed: float
    expected: float
    kappa: float
    labels_a: dict[str, int]
    labels_b: dict[str, int]

    @property
    def interpretation(self) -> str:
        """Landis & Koch interpretation for reporting."""
        if self.kappa < 0:
            return "poor"
        if self.kappa <= 0.20:
            return "slight"
        if self.kappa <= 0.40:
            return "fair"
        if self.kappa <= 0.60:
            return "moderate"
        if self.kappa <= 0.80:
            return "substantial"
        return "almost_perfect"


def cohen_kappa(pairs: Sequence[tuple[str, str]]) -> AgreementResult:
    """Compute Cohen's kappa for paired categorical labels.

    Args:
        pairs: ``(label_a, label_b)`` for every item labeled by both annotators.
            Labels must be non-empty; callers filter missing annotations.

    Returns:
        AgreementResult with observed agreement, expected agreement and kappa.
        With no pairs, all values are 0.

    Raises:
        ValueError: If a pair contains an empty label.
    """
    if not pairs:
        return AgreementResult(0, 0.0, 0.0, 0.0, {}, {})
    if any(not left or not right for left, right in pairs):
        raise ValueError("Labels must be non-empty; filter missing annotations first.")

    total = len(pairs)
    observed = sum(1 for left, right in pairs if left == right) / total
    left_counts = Counter(left for left, _ in pairs)
    right_counts = Counter(right for _, right in pairs)
    expected = sum(
        (left_counts[label] / total) * (right_counts[label] / total)
        for label in set(left_counts) | set(right_counts)
    )
    if expected >= 1.0:
        kappa = 1.0 if observed >= 1.0 else 0.0
    else:
        kappa = (observed - expected) / (1.0 - expected)
    return AgreementResult(
        pairs=total,
        observed=round(observed, 4),
        expected=round(expected, 4),
        kappa=round(kappa, 4),
        labels_a=dict(left_counts),
        labels_b=dict(right_counts),
    )
