"""Unit tests for Cohen's kappa helper."""

import pytest
from app.application.services.agreement import cohen_kappa


def test_perfect_agreement_returns_one() -> None:
    result = cohen_kappa([("1", "1"), ("0", "0"), ("1", "1")])

    assert result.pairs == 3
    assert result.observed == 1.0
    assert result.kappa == 1.0
    assert result.interpretation == "almost_perfect"


def test_chance_agreement_returns_zero() -> None:
    result = cohen_kappa([("1", "1"), ("1", "0"), ("0", "1"), ("0", "0")])

    assert result.observed == 0.5
    assert result.expected == 0.5
    assert result.kappa == 0.0


def test_known_example_returns_four_tenths() -> None:
    # 50 items: 20 both yes, 15 both no, 10 A yes/B no, 5 A no/B yes.
    pairs = (
        [("1", "1")] * 20
        + [("0", "0")] * 15
        + [("1", "0")] * 10
        + [("0", "1")] * 5
    )

    result = cohen_kappa(pairs)

    assert result.observed == pytest.approx(0.70)
    assert result.expected == pytest.approx(0.50)
    assert result.kappa == pytest.approx(0.40)
    assert result.interpretation == "fair"


def test_empty_pairs_are_zero() -> None:
    result = cohen_kappa([])

    assert result.pairs == 0
    assert result.kappa == 0.0


def test_empty_label_is_rejected() -> None:
    with pytest.raises(ValueError, match="non-empty"):
        cohen_kappa([("1", "")])
