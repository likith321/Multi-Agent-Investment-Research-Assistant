"""Source-boundary regressions and a complete offline research run."""
import importlib
import json
import os
from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from pydantic import ValidationError

from state.research_state import ResearchState
from state.source_models import FinancialTrend, NewsItem
from tools import filing_tools, finance_tools, news_tools
from tools.evidence_strength import newest_news_date


@pytest.mark.parametrize("kwargs", [
    {"news": [{"unexpected": "missing title"}]},
    {"fundamentals": {"trailing_pe": "not-a-number"}},
    {"stock_price": float("nan")},
    {"retrieved_passages": [{"text": "", "source": "10-K"}]},
])
def test_state_rejects_malformed_sources(kwargs):
    with pytest.raises(ValidationError):
        ResearchState(ticker="NVDA", **kwargs)


def test_assignment_validates_and_keeps_dictionary_interface():
    state = ResearchState(ticker="NVDA")
    state.news = [{"title": "A headline", "link": "https://example.com/a"}]
    state.fundamentals = {"trailing_pe": 15.0}
    assert state.news[0].get("title") == "A headline"
    assert state.fundamentals.get("trailing_pe") == 15.0
    with pytest.raises(ValidationError):
        state.stock_price = "invalid"
    with pytest.raises(ValidationError):
        state.news = [{"title": ""}]


def test_trend_axes_must_match():
    with pytest.raises(ValidationError):
        FinancialTrend(series="Revenue", years=[2024, 2025], values=[100.0], trend="growing", unit="USD")


def test_news_timeout_normalization_and_deduplication(monkeypatch):
    response = Mock(content=b"rss bytes")
    request = Mock(return_value=response)
    monkeypatch.setattr(news_tools.requests, "get", request)
    entries = [
        {"title": " Example headline ", "link": "https://example.com/a", "published": "Mon, 26 Oct 2026 10:00:00 GMT"},
        {"title": "example headline", "link": "https://example.com/b"},
        {"title": "Another headline", "link": "https://example.com/a"},
        {"title": "", "link": "https://example.com/c"},
    ]
    parser = Mock(return_value=SimpleNamespace(entries=entries))
    monkeypatch.setattr(news_tools.feedparser, "parse", parser)
    items = news_tools._from_google_rss("BRK.B")
    assert len(items) == 1
    assert items[0]["title"] == "Example headline"
    assert items[0]["retrieved_via"] == "google_rss"
    assert items[0]["date"] == "2026-10-26T10:00:00+00:00"
    assert newest_news_date(items) == datetime(2026, 10, 26, 10, tzinfo=timezone.utc)
    assert request.call_args.kwargs["timeout"] == news_tools.REQUEST_TIMEOUT
    parser.assert_called_once_with(b"rss bytes")


def test_yahoo_null_urls_and_legacy_story(monkeypatch):
    stories = [
        {"content": {"title": "Nullable URL", "provider": None, "clickThroughUrl": None}},
        {"title": "Legacy story", "publisher": "Publisher", "link": "https://example.com/legacy", "providerPublishTime": 1704067200},
    ]
    monkeypatch.setattr(news_tools.yf, "Ticker", lambda _: SimpleNamespace(news=stories))
    items = news_tools._from_yfinance("NVDA")
    assert len(items) == 2
    assert items[0]["link"] == ""
    assert items[1]["source"] == "Publisher"
    assert items[1]["date"] == "2024-01-01T00:00:00+00:00"
    assert NewsItem(title="Unknown date", date="someday").date == ""


def test_rss_failures_keep_yahoo_fallback(monkeypatch):
    rss = Mock(side_effect=TimeoutError)
    expected = [{"title": "Yahoo fallback"}]
    monkeypatch.setattr(news_tools, "_from_google_rss", rss)
    monkeypatch.setattr(news_tools, "_from_yfinance", lambda _: expected)
    monkeypatch.setattr(news_tools.time, "sleep", lambda _: None)
    assert news_tools.get_news("NVDA") == expected
    assert rss.call_count == 2


def test_bad_financial_numbers_are_missing_not_scored(monkeypatch):
    info = {"currentPrice": 100, "trailingPE": "bad", "profitMargins": float("nan"), "revenueGrowth": True}
    monkeypatch.setattr(finance_tools.yf, "Ticker", lambda _: SimpleNamespace(info=info))
    data = finance_tools.get_stock_data("NVDA")
    assert data["stock_price"] == 100
    for key in ["trailing_pe", "profit_margin", "revenue_growth"]:
        assert data[key] is None
    assert "Ignored invalid" in data["_source_status"]["message"]
    assert finance_tools.score_all_metrics(data)[0]["verdict"] == "no data"


def test_provider_failure_is_not_an_invalid_ticker(monkeypatch):
    gatherer = importlib.import_module("agents.data_gatherer")
    from orchestration.graph import check_ticker_valid
    monkeypatch.setattr(gatherer, "get_stock_data", lambda _: {"company_name": "NVDA", "stock_price": None})
    monkeypatch.setattr(gatherer, "get_news", lambda _: [])
    monkeypatch.setattr(gatherer, "get_financial_trends", lambda _: [])
    monkeypatch.setattr(gatherer, "save_audit", lambda *a, **kw: None)
    state = gatherer.data_gatherer(ResearchState(ticker="NVDA"))
    assert not any("Invalid ticker" in warning for warning in state.warnings)
    assert state.source_statuses["market"]["status"] == "unavailable"
    assert check_ticker_valid(state) == "end"


def _cached_filing(tmp_path, monkeypatch):
    folder = tmp_path / "sec-edgar-filings" / "TEST" / "10-K" / "0000000000-25-000001"
    folder.mkdir(parents=True)
    path = folder / "full-submission.txt"
    path.write_text("FILED AS OF DATE: 20250115\nITEM 1A RISK FACTORS\nCompetition risk.\nITEM 1B\nITEM 7 DISCUSSION\nRevenue grew.\nITEM 7A")
    monkeypatch.setattr(filing_tools, "DOWNLOAD_DIR", str(tmp_path))
    monkeypatch.setattr(filing_tools, "_sec_identity", lambda: ("Test", "test@example.com"))
    monkeypatch.setattr(filing_tools, "_last_refresh_checks", {})
    return path


def test_actual_filing_date_separate_from_download_time(tmp_path, monkeypatch):
    path = _cached_filing(tmp_path, monkeypatch)
    downloader = Mock()
    monkeypatch.setattr(filing_tools, "Downloader", downloader)
    result = filing_tools.fetch_filing_text("TEST")
    assert result["filing_date"] == "2025-01-15"
    assert result["filing_downloaded_at"] == filing_tools._downloaded_at(path)
    assert "Competition risk" in result["text"]
    assert "Revenue grew" in result["text"]
    downloader.assert_not_called()


def test_stale_filing_refresh_failure_preserves_cached_evidence(tmp_path, monkeypatch):
    path = _cached_filing(tmp_path, monkeypatch)
    old_stamp = datetime(2025, 1, 16, tzinfo=timezone.utc).timestamp()
    os.utime(path, (old_stamp, old_stamp))
    download = Mock(side_effect=ConnectionError)
    monkeypatch.setattr(filing_tools, "Downloader", lambda *args: SimpleNamespace(get=download))
    monkeypatch.setattr(filing_tools.time, "sleep", lambda _: None)
    result = filing_tools.fetch_filing_text("TEST")
    assert "Competition risk" in result["text"]
    assert "using the cached filing" in result["warning"]
    assert download.call_count == 2
    # Do not hammer SEC on every rerun after a failed refresh.
    filing_tools.fetch_filing_text("TEST")
    assert download.call_count == 2


def test_missing_filing_header_never_uses_save_date(tmp_path):
    path = tmp_path / "filing.html"
    path.write_text("<html>A filing without SEC header metadata</html>")
    assert filing_tools._file_date(path) == ""


def test_full_pipeline_keeps_ui_contract_and_verifies_price(tmp_path, monkeypatch):
    from persistence import audit_store
    from ui import runner
    gatherer = importlib.import_module("agents.data_gatherer")
    retriever = importlib.import_module("agents.retrieval_agent")
    monkeypatch.setattr(audit_store, "DB_PATH", str(tmp_path / "audit.db"))
    monkeypatch.setattr(runner, "_check_api_key", lambda: None)
    monkeypatch.setattr(gatherer, "get_stock_data", lambda _: {
        "company_name": "Test Company", "stock_price": 100.0,
        "trailing_pe": 15.0, "profit_margin": 0.3,
    })
    monkeypatch.setattr(gatherer, "get_news", lambda _: [{"title": "Company results", "source": "Test", "link": "https://example.com/news", "date": "2026-10-26T10:00:00+00:00"}])
    monkeypatch.setattr(gatherer, "get_financial_trends", lambda _: [])
    calls = []
    def retrieve(ticker, query, run_id):
        calls.append(query)
        return {"context": "Filing evidence", "passages": [{"text": "Filing evidence", "source": "10-K TEST"}],
                "filing_date": "2025-01-15", "filing_downloaded_at": "2026-10-26T10:00:00+00:00", "warning": ""}
    monkeypatch.setattr(retriever, "retrieve_context", retrieve)
    report = {"summary": "The price is 100 [1].", "bullish": ["Evidence [1]"], "bearish": ["Risk [1]"],
              "research_leaning": "Mixed", "key_figures": [{"label": "Price", "value": 100.0, "data_key": "stock_price"}]}
    for module, response in [
        ("agents.sentiment_analyst", "Mixed sentiment"),
        ("agents.risk_analyst", "Competition risk"),
        ("agents.report_writer", json.dumps(report)),
        ("agents.critic_agent", json.dumps({"score": 8, "issues": [], "verdict": "APPROVED"})),
    ]:
        monkeypatch.setattr(importlib.import_module(module), "ask_llm", lambda *a, _response=response, **kw: _response)
    result = runner.run_research("TEST")
    assert result["stock_price"] == 100.0
    assert result["numbers_check"]["passed"] is True
    assert result["report"]["research_leaning"] == "Mixed"
    assert result["risk_analysis"] == "Competition risk"
    assert result["sentiment_analysis"] == "Mixed sentiment"
    assert isinstance(result["news"][0], dict)
    assert len(result["fundamental_metrics"]) == 9
    assert result["filing_date"] == "2025-01-15"
    assert result["source_statuses"]["filing"]["status"] == "ok"
    assert len(calls) == 1 and "AI growth" not in calls[0]
    assert len(audit_store.get_audit_trail(result["run_id"])) == 7
    saved, _ = audit_store.get_report_run(result["run_id"])
    assert saved["report"] == result["report"]


def test_stale_filing_refresh_selects_newer_submission(tmp_path, monkeypatch):
    old_path = _cached_filing(tmp_path, monkeypatch)
    old_stamp = datetime(2025, 1, 16, tzinfo=timezone.utc).timestamp()
    os.utime(old_path, (old_stamp, old_stamp))
    def download(*args, **kwargs):
        folder = old_path.parents[1] / "0000000000-26-000002"
        folder.mkdir()
        (folder / "full-submission.txt").write_text(
            "FILED AS OF DATE: 20260115\nITEM 1A RISK FACTORS\nNew filing evidence.\nITEM 1B")
    monkeypatch.setattr(filing_tools, "Downloader", lambda *args: SimpleNamespace(get=download))
    result = filing_tools.fetch_filing_text("TEST")
    assert result["filing_date"] == "2026-01-15"
    assert "New filing evidence" in result["text"]


def test_filing_date_label_preserves_older_saved_history():
    from ui.views import data_as_of_line
    legacy = {"filing_date": "2026-10-26"}
    current = {"filing_date": "2025-01-15", "filing_downloaded_at": "2026-10-26T10:00:00+00:00"}
    assert "Filing saved 2026-10-26" in data_as_of_line(legacy)
    assert "Filing date 2025-01-15" in data_as_of_line(current)
