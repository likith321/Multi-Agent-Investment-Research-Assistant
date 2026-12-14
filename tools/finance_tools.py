"""Fetches price and fundamental data from yfinance, plus plain-English scores.
Thresholds live in SCORE_RULES at the top so they are easy to explain and change.
Missing values become verdict "no data" instead of a guess.
"""
import math
import time
from datetime import datetime, timezone

import yfinance as yf
from pydantic import ValidationError

from state.source_models import FinancialTrend, Fundamentals

# One clearly commented rule per metric. Read a row as:
#   good when value is on the good side of good_upto, weak when past weak_from, else neutral.
# "higher_is_better" flips the direction (used for margins and growth).
# These cutoffs are rough teaching defaults, not professional advice.
SCORE_RULES = {
    "trailing_pe": {  # price paid per $1 of past earnings; lower = cheaper
        "label": "Trailing P/E", "higher_is_better": False,
        "good_upto": 20, "weak_from": 30,
        "meaning": "What you pay today for each $1 of last year's earnings.",
    },
    "forward_pe": {  # same idea but against forecast earnings
        "label": "Forward P/E", "higher_is_better": False,
        "good_upto": 18, "weak_from": 28,
        "meaning": "What you pay today for each $1 of forecast earnings.",
    },
    "peg_ratio": {  # P/E divided by growth; under ~1 can mean cheap vs growth
        "label": "PEG ratio", "higher_is_better": False,
        "good_upto": 1.0, "weak_from": 2.0,
        "meaning": "Price for growth: below ~1 can mean cheap versus growth.",
    },
    "price_to_book": {  # market price vs accounting book value
        "label": "Price / Book", "higher_is_better": False,
        "good_upto": 3, "weak_from": 8,
        "meaning": "Market price versus the accounting value of net assets.",
    },
    "profit_margin": {  # fraction of revenue kept as profit (0.25 = 25%)
        "label": "Profit margin", "higher_is_better": True,
        "good_upto": 0.20, "weak_from": 0.05,
        "meaning": "Share of each sales dollar kept as profit.",
    },
    "revenue_growth": {  # yearly revenue change (0.10 = +10%)
        "label": "Revenue growth", "higher_is_better": True,
        "good_upto": 0.10, "weak_from": 0.0,
        "meaning": "How fast yearly sales are growing.",
    },
    "debt_to_equity": {  # yfinance scale (~50 = 50% debt vs equity)
        "label": "Debt / Equity", "higher_is_better": False,
        "good_upto": 50, "weak_from": 150,
        "meaning": "Debt load versus shareholder equity; lower is safer.",
    },
    "free_cash_flow": {  # cash left after spending; positive funds dividends/buybacks
        "label": "Free cash flow", "higher_is_better": True,
        "good_upto": 0, "weak_from": 0,
        "meaning": "Cash left after spending; positive funds dividends and buybacks.",
    },
    "week_52_position": {  # 0 = 52-week low, 1 = 52-week high (momentum read)
        "label": "52-week position", "higher_is_better": True,
        "good_upto": 0.7, "weak_from": 0.3,
        "meaning": "Where the price sits between its 52-week low (0) and high (1).",
    },
}


def score_metric(name: str, value):
    """Score one metric as good / neutral / weak (or no data when missing)."""
    rule = SCORE_RULES[name]
    if value is None:
        return {"name": rule["label"], "value": None, "verdict": "no data",
                "meaning": rule["meaning"] + " (No data available.)"}
    if rule["higher_is_better"]:
        verdict = "good" if value > rule["good_upto"] else ("weak" if value < rule["weak_from"] else "neutral")
    else:
        verdict = "good" if value < rule["good_upto"] else ("weak" if value > rule["weak_from"] else "neutral")
    # Free cash flow at exactly 0 is neither good nor weak.
    if name == "free_cash_flow" and value == 0:
        verdict = "neutral"
    return {"name": rule["label"], "value": round(value, 4) if isinstance(value, float) else value,
            "verdict": verdict, "meaning": rule["meaning"]}


def score_all_metrics(raw: dict):
    """Score every metric in SCORE_RULES against raw yfinance numbers."""
    return [score_metric(name, raw.get(name)) for name in SCORE_RULES]


# Rule for multi-year trend labels: compare the newest year against the oldest year
# with data. Over +5% reads as growing, under -5% as declining, anything between as
# flat. Simple first-to-last change, not a forecast — it only describes the past.
TREND_UP_PCT = 0.05
TREND_DOWN_PCT = -0.05
TREND_YEARS = 5  # how many annual statements to pull at most


def label_trend(values):
    """Label a year-ordered value list growing / flat / declining (or not enough data)."""
    points = [v for v in values if v is not None]
    if len(points) < 2 or not points[0]:
        return "not enough data"  # need two real points and a non-zero base
    change = (points[-1] - points[0]) / abs(points[0])
    if change > TREND_UP_PCT:
        return "growing"
    if change < TREND_DOWN_PCT:
        return "declining"
    return "flat"


def _finite_number(value):
    """Missing, malformed, boolean, and infinite numbers stay unavailable."""
    if value is None or isinstance(value, bool):
        return None
    try:
        number = float(value)
        return number if math.isfinite(number) else None
    except (TypeError, ValueError, OverflowError):
        return None


def _row_map(frame, names):
    """Pull one annual series as {year: value}, newest TREND_YEARS years. Empty when missing."""
    for name in names:  # row labels vary slightly between tickers
        if name in frame.index:
            series = frame.loc[name].dropna().iloc[:TREND_YEARS]
            out = {}
            for col, value in series.items():
                year = col.year if hasattr(col, "year") else str(col)
                number = _finite_number(value)
                if number is not None:
                    out[year] = number
            return out
    return {}


def get_financial_trends(ticker: str):
    """Pull up to 5 years of revenue, net income, operating margin and free cash flow.

    Each trend is {series, years, values, trend, unit}. Missing rows or years are
    skipped, never zero-filled, with one retry around the download.
    """
    trends = []
    for attempt in (0, 1):  # one retry: statement downloads occasionally fail
        try:
            stock = yf.Ticker(ticker)
            income, cash = stock.financials, stock.cashflow
            break
        except Exception:
            if attempt == 1:
                return []
            time.sleep(1)
    try:
        revenue = _row_map(income, ["Total Revenue", "TotalRevenue"])
        net_income = _row_map(income, ["Net Income", "NetIncome"])
        operating_income = _row_map(income, ["Operating Income", "OperatingIncome", "EBIT"])
        operating_cf = _row_map(cash, ["Operating Cash Flow", "OperatingCashFlow"])
        capex = _row_map(cash, ["Capital Expenditure", "CapitalExpenditure"])
        fcf_reported = _row_map(cash, ["Free Cash Flow", "FreeCashFlow"])
        years = sorted(revenue)  # revenue years anchor every series
        if not years:
            return []

        def aligned(mapping):
            """Values on the shared year axis, None where a year is missing."""
            return [mapping.get(y) for y in years]

        revenue_values = aligned(revenue)
        margin_values = [(o / r) if (o is not None and r) else None
                         for o, r in zip(aligned(operating_income), revenue_values)]
        if not any(v is not None for v in fcf_reported.values()) and operating_cf and capex:
            # Free cash flow = cash from operations minus capital spending (capex is negative).
            fcf_values = [(operating_cf.get(y) + capex.get(y))
                          if (operating_cf.get(y) is not None and capex.get(y) is not None) else None
                          for y in years]
        else:
            fcf_values = aligned(fcf_reported)

        candidates = [
            ("Revenue", revenue_values, "USD"),
            ("Net income", aligned(net_income), "USD"),
            ("Operating margin", margin_values, "ratio"),
            ("Free cash flow", fcf_values, "USD"),
        ]
        for series, values, unit in candidates:
            if len([v for v in values if v is not None]) >= 2:
                try:
                    trend = FinancialTrend(series=series, years=years, values=values,
                                           trend=label_trend(values), unit=unit)
                    trends.append(trend.model_dump())
                except ValidationError:
                    continue
    except Exception:
        return trends  # partial trends still beat none; caller warns when empty
    return trends


def get_stock_data(ticker: str):
    """Fetch the same metrics, with explicit source status and finite numbers."""
    info = {}
    status = "unavailable"
    message = "Market data provider returned no usable quote or financial metrics."
    for attempt in (0, 1):
        try:
            info = yf.Ticker(ticker).info or {}
            if not isinstance(info, dict):
                info = {}
            break
        except Exception:
            status = "error"
            message = "Market data provider could not be reached or rejected the request."
            if attempt == 0:
                time.sleep(1)
    mapping = {
        "stock_price": "currentPrice", "trailing_pe": "trailingPE",
        "forward_pe": "forwardPE", "peg_ratio": "pegRatio",
        "price_to_book": "priceToBook", "profit_margin": "profitMargins",
        "revenue_growth": "revenueGrowth", "debt_to_equity": "debtToEquity",
        "free_cash_flow": "freeCashflow",
    }
    numbers = {name: _finite_number(info.get(key)) for name, key in mapping.items()}
    invalid = [name for name, key in mapping.items()
               if info.get(key) is not None and numbers[name] is None]
    price = numbers["stock_price"]
    low, high = _finite_number(info.get("fiftyTwoWeekLow")), _finite_number(info.get("fiftyTwoWeekHigh"))
    position = None
    if price is not None and low is not None and high is not None and high != low:
        position = _finite_number((price - low) / (high - low))
    numbers["week_52_position"] = position
    if any(value is not None for value in numbers.values()):
        status, message = "ok", ""
    if invalid:
        message += (" " if message else "") + "Ignored invalid numeric fields: " + ", ".join(invalid) + "."
    return {
        "company_name": info["longName"] if isinstance(info.get("longName"), str) and info["longName"].strip() else ticker,
        **Fundamentals.model_validate(numbers).model_dump(exclude_unset=True),
        "_source_status": {
            "source": "yfinance", "status": status,
            "fetched_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "message": message,
        },
    }
