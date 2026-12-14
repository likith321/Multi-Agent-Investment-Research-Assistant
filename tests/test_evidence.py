"""Tests code-based evidence grading (no network, no LLM needed)."""
from email.utils import format_datetime
from datetime import datetime, timedelta, timezone

from tools.evidence_strength import describe_news_dates, grade_evidence, newest_news_date


def _news(count, days_old=2):
    """Build fake news items dated `days_old` days ago."""
    stamp = format_datetime(datetime.now(timezone.utc) - timedelta(days=days_old))
    return [{"title": f"story {i}", "source": "Test", "link": "", "date": stamp} for i in range(count)]


def test_full_evidence_grades_high():
    """Filing + 5 fresh news + price + good critic = High, with reasons."""
    grading = grade_evidence(True, _news(6), True, 8, numbers_check=True)
    assert grading["strength"] == "High"
    assert any("filing available" in r for r in grading["reasons"])
    assert any("critic 8/10" in r for r in grading["reasons"])


def test_thin_evidence_grades_low():
    """No filing, no news, no price, weak critic = Low."""
    grading = grade_evidence(False, [], False, 3)
    assert grading["strength"] == "Low"
    assert "no SEC filing available" in grading["reasons"]
    assert "no news items found" in grading["reasons"]


def test_partial_evidence_grades_medium_with_reasons():
    """Filing but only 2 news items lands Medium and says why."""
    grading = grade_evidence(True, _news(2), True, 7)
    assert grading["strength"] == "Medium"
    assert any("only 2 news items" in r for r in grading["reasons"])
    assert "numbers check pending" in grading["reasons"]  # Phase 4 wires the real check


def test_stale_news_is_not_fresh():
    """60-day-old news does not count as fresh evidence."""
    grading = grade_evidence(True, _news(6, days_old=60), True, 8)
    assert grading["strength"] == "Medium"
    assert "older than 30 days" in " ".join(grading["reasons"])


def test_news_date_range_description():
    """The UI date line summarises count and span, or admits unknown dates."""
    assert "6 items" in describe_news_dates(_news(6))
    assert describe_news_dates([]) == "no news items"
    assert "dates unavailable" in describe_news_dates([{"title": "x", "date": "someday"}])
    assert newest_news_date([{"date": ""}]) is None
