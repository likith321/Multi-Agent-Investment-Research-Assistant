"""First pipeline step: fetches price, fundamentals and news for the ticker.
Empty results are kept empty and reported in state.warnings, never invented.
"""
import time
from datetime import datetime, timezone

from persistence.audit_store import save_audit
from tools.finance_tools import get_financial_trends, get_stock_data
from tools.news_tools import get_news


def data_gatherer(state):
    """Fetch stock data + news, stash warnings, and log the step."""
    started = time.time()
    state.data_as_of = datetime.now(timezone.utc).isoformat(timespec="seconds")  # "Data as of" stamp
    stock_data = dict(get_stock_data(state.ticker))
    market_status = stock_data.pop("_source_status", None)

    state.company_name = stock_data.pop("company_name", state.ticker)
    state.stock_price = stock_data.get("stock_price")
    state.fundamentals = stock_data

    state.news = get_news(state.ticker)
    news_fetched_at = datetime.now(timezone.utc).isoformat(timespec="seconds")
    state.financial_trends = get_financial_trends(state.ticker)
    trends_fetched_at = datetime.now(timezone.utc).isoformat(timespec="seconds")

    # An empty provider response is not proof that the ticker is invalid.
    has_fundamentals = any(v is not None for k, v in state.fundamentals.items() if k != "analysis")
    market_available = state.stock_price is not None or has_fundamentals
    if market_status is None:
        market_status = {"source": "yfinance", "status": "ok" if market_available else "unavailable",
                         "fetched_at": state.data_as_of, "message": ""}
    state.source_statuses = {
        **state.source_statuses,
        "market": market_status,
        "news": {"source": state.news[0].get("retrieved_via", "news") if state.news else "news",
                 "status": "ok" if state.news else "unavailable",
                 "fetched_at": news_fetched_at, "message": ""},
        "financial_trends": {"source": "yfinance", "status": "ok" if state.financial_trends else "unavailable",
                             "fetched_at": trends_fetched_at, "message": ""},
    }
    if not market_available:
        state.warnings.append(
            "Market data unavailable: could not verify the symbol or retrieve its financial data. Please retry."
        )
        state.audit_log.append("Data Gatherer: market data unavailable; stopped early.")
        save_audit("data_gatherer", "Market data unavailable - stopped early",
                   run_id=state.run_id, ticker=state.ticker,
                   duration_ms=int((time.time() - started) * 1000))
        return state
    if market_status.get("message"):
        state.warnings.append(market_status["message"])

    if not state.news:
        state.warnings.append("News unavailable: both Google RSS and yfinance returned nothing.")
    if state.stock_price is None:
        state.warnings.append("Price data unavailable from yfinance.")
    if not state.financial_trends:
        state.warnings.append("Multi-year financial statements unavailable from yfinance.")

    state.audit_log.append("Data Gatherer completed")
    save_audit("data_gatherer", "Fetched stock and news data",
               run_id=state.run_id, ticker=state.ticker,
               duration_ms=int((time.time() - started) * 1000))
    return state
