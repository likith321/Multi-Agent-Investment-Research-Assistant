"""Tests critic + report JSON parsing, including markdown code fences (no network)."""
import pytest

from agents.critic_agent import parse_critic_json
from agents.report_writer import parse_report_json


def test_critic_parses_clean_json():
    """A well-formed critic reply validates as-is."""
    parsed = parse_critic_json('{"score": 8, "issues": ["add risks"], "verdict": "REVISE"}')
    assert parsed["verdict"] == "REVISE" and parsed["score"] == 8


def test_critic_parses_fenced_json():
    """Code fences around the JSON are stripped before validating."""
    parsed = parse_critic_json('```json\n{"score": 9, "issues": [], "verdict": "APPROVED"}\n```')
    assert parsed["verdict"] == "APPROVED"


def test_critic_rejects_bad_verdict():
    """Anything outside APPROVED/REVISE fails validation (router needs exact words)."""
    with pytest.raises(Exception):
        parse_critic_json('{"score": 5, "issues": [], "verdict": "MAYBE"}')


def test_report_parses_and_fills_sources():
    """A valid summary validates; empty sources fall back to the real source list."""
    raw = ('{"summary": "s", "bullish": ["b"], "bearish": ["r"], '
           '"research_leaning": "Mixed", "sources": []}')
    parsed = parse_report_json(raw, ["10-K NVDA, chunk 0"])
    assert parsed["research_leaning"] == "Mixed" and parsed["sources"] == ["10-K NVDA, chunk 0"]


def test_report_defaults_cover_missing_boilerplate():
    """Sources and disclaimer are guaranteed even when the model omits them."""
    raw = ('{"summary": "s", "bullish": ["b"], "bearish": ["r"], '
           '"research_leaning": "Cautious"}')
    parsed = parse_report_json(raw, ["10-K NVDA, chunk 0"])
    assert parsed["sources"] == ["10-K NVDA, chunk 0"]
    assert "Not financial advice" in parsed["disclaimer"]


def test_report_rejects_advice_labels():
    """Buy/Hold/Sell no longer validates: the schema only allows a leaning."""
    with pytest.raises(Exception):
        parse_report_json('{"summary": "s", "bullish": [], "bearish": [], '
                          '"research_leaning": "Buy"}', [])


def test_report_parses_verdict_card_and_scenarios():
    """Top reasons, biggest risk, watch items and 3 scenarios validate as-is."""
    raw = ('{"summary": "s", "bullish": ["b"], "bearish": ["r"], "research_leaning": "Mixed", '
           '"top_reasons": ["cheap [1]", "growth [2]", "cash [3]"], '
           '"biggest_risk": "competition [1]", "watch_items": ["margin below 50%", "export news"], '
           '"scenarios": [{"name": "Bull", "narrative": "n", "what_would_need": "w", "evidence": "[1]"}, '
           '{"name": "Base", "narrative": "n", "what_would_need": "w", "evidence": "[2]"}, '
           '{"name": "Bear", "narrative": "n", "what_would_need": "w", "evidence": "[3]"}]}')
    parsed = parse_report_json(raw, [])
    assert len(parsed["top_reasons"]) == 3 and parsed["biggest_risk"].startswith("competition")
    assert len(parsed["watch_items"]) == 2
    assert [s["name"] for s in parsed["scenarios"]] == ["Bull", "Base", "Bear"]
