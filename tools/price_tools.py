"""Daily price history plus code-computed moving averages and a plain-language trend line.
No predictions anywhere: the trend sentence only describes where the price sits.
"""
import time

import yfinance as yf

# How the trend sentence is chosen: compare the latest close against the longest
# average available. Above it reads as an uptrend, below it a downtrend. Purely
# descriptive of the past — it says nothing about tomorrow.
MA_SHORT = 50
MA_LONG = 200


def get_price_history(ticker: str, period: str = "1y"):
    """Download daily closes (period like 6mo/1y/5y), with one retry. None on failure."""
    for attempt in (0, 1):  # one retry: history downloads occasionally fail
        try:
            history = yf.Ticker(ticker).history(period=period, auto_adjust=True)
            return history if not history.empty else None
        except Exception:
            if attempt == 1:
                return None
            time.sleep(1)
    return None


def add_moving_averages(history):
    """Add MA50/MA200 columns; short histories simply leave the long average empty."""
    history = history.copy()
    history["MA50"] = history["Close"].rolling(MA_SHORT, min_periods=1).mean()
    history["MA200"] = history["Close"].rolling(MA_LONG, min_periods=MA_LONG).mean()
    return history


def trend_sentence(history):
    """Describe the price against its longest available average, in plain words."""
    closes = history["Close"].dropna()
    if len(closes) < MA_SHORT:
        return "Not enough price history to describe a trend."
    baseline = history["MA200"].dropna()
    label, days = "200-day", MA_LONG
    if baseline.empty:  # less than 200 days: fall back to the 50-day average
        baseline, label, days = history["MA50"].dropna(), "50-day", MA_SHORT
    latest, average = closes.iloc[-1], baseline.iloc[-1]
    direction = "above" if latest >= average else "below"
    trend = "uptrend" if latest >= average else "downtrend"
    return (f"Price is {direction} its {label} average, which usually signals "
            f"a long-term {trend}. This describes the past, not a prediction.")


def year_high_low(history):
    """Return (high, low) of the given history for the 52-week markers."""
    closes = history["Close"].dropna()
    if closes.empty:
        return None, None
    return float(closes.max()), float(closes.min())
