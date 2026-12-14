"""Unit tests for anti-hallucination numbers check.
Tests matching figures, wrong figures, missing keys, rounding tolerance,
and proves that deliberate data corruption is caught.
"""
from tools.numbers_check import is_figure_close, verify_figures


def test_matching_figures():
    """Verify that exact and close numerical values pass verification."""
    report = {
        "key_figures": [
            {"label": "Trailing P/E", "value": 25.4, "data_key": "trailing_pe"},
            {"label": "Forward P/E", "value": 20.0, "data_key": "forward_pe"},
        ]
    }
    source_data = {
        "trailing_pe": 25.4,
        "forward_pe": 20.0,
    }
    result = verify_figures(report, source_data)
    assert result["total"] == 2
    assert result["verified"] == 2
    assert result["mismatched"] == 0
    assert result["passed"] is True


def test_wrong_figure_and_corruption():
    """Prove that a hallucinated/corrupted figure is flagged as a mismatch."""
    report = {
        "key_figures": [
            {"label": "Trailing P/E", "value": 99.9, "data_key": "trailing_pe"},  # Corrupted value!
            {"label": "Forward P/E", "value": 20.0, "data_key": "forward_pe"},
        ]
    }
    source_data = {
        "trailing_pe": 25.4,
        "forward_pe": 20.0,
    }
    result = verify_figures(report, source_data)
    assert result["total"] == 2
    assert result["verified"] == 1
    assert result["mismatched"] == 1
    assert result["passed"] is False
    assert result["details"][0]["status"] == "mismatched"
    assert "Mismatched" in result["details"][0]["message"]


def test_missing_data_key():
    """Verify handling when a data key is not present in source data."""
    report = {
        "key_figures": [
            {"label": "Unknown Metric", "value": 10.5, "data_key": "unknown_metric_key"},
        ]
    }
    source_data = {
        "trailing_pe": 25.4,
    }
    result = verify_figures(report, source_data)
    assert result["total"] == 1
    assert result["not_found"] == 1
    assert result["passed"] is False


def test_rounding_tolerance():
    """Verify that slight rounding (e.g., 0.2483 rounded to 0.25) passes within tolerance."""
    assert is_figure_close(0.25, 0.2483) is True
    assert is_figure_close(25.42, 25.40) is True

    report = {
        "key_figures": [
            {"label": "Profit Margin", "value": 0.25, "data_key": "profit_margin"},
        ]
    }
    source_data = {
        "profit_margin": 0.2483,
    }
    result = verify_figures(report, source_data)
    assert result["total"] == 1
    assert result["verified"] == 1
    assert result["mismatched"] == 0
    assert result["passed"] is True
