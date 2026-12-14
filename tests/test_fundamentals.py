"""Tests the transparent fundamentals scoring rules (no network needed)."""
from tools.finance_tools import score_all_metrics, score_metric


def test_good_cheap_stock():
    """Low P/E and strong margin should score good."""
    assert score_metric("trailing_pe", 15)["verdict"] == "good"
    assert score_metric("profit_margin", 0.30)["verdict"] == "good"


def test_weak_expensive_stock():
    """High P/E and shrinking sales should score weak."""
    assert score_metric("trailing_pe", 45)["verdict"] == "weak"
    assert score_metric("revenue_growth", -0.05)["verdict"] == "weak"


def test_neutral_middle_values():
    """In-between values land on neutral."""
    assert score_metric("trailing_pe", 25)["verdict"] == "neutral"
    assert score_metric("peg_ratio", 1.5)["verdict"] == "neutral"


def test_missing_values_are_no_data():
    """None never guesses: every metric reports no data."""
    for scored in score_all_metrics({}):
        assert scored["verdict"] == "no data"
        assert scored["value"] is None
    assert len(score_all_metrics({})) == 9  # one row per rule in SCORE_RULES
