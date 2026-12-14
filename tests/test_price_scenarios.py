"""Tests price history math and the chart builder on synthetic data (no network)."""
import pandas as pd

from tools.finance_tools import label_trend
from tools.price_tools import add_moving_averages, trend_sentence, year_high_low
from ui.charts import build_price_figure
from ui.views import verdict_card_data


def _prices(days, start=100.0, step=0.5):
    """Fake daily closes rising by `step` a day."""
    dates = pd.date_range("2024-01-01", periods=days, freq="D")
    return pd.DataFrame({"Close": [start + i * step for i in range(days)]}, index=dates)


def test_moving_averages_and_uptrend_sentence():
    """A rising 250-day series sits above its 200-day average."""
    history = add_moving_averages(_prices(250))
    assert round(history["MA50"].iloc[-1], 1) > history["Close"].iloc[0]
    assert not history["MA200"].dropna().empty  # 250 days fill the long average
    assert "above its 200-day average" in trend_sentence(history)
    assert "not a prediction" in trend_sentence(history)


def test_short_history_falls_back_and_warns():
    """60 days use the 50-day average; under 50 days admit there is no trend."""
    assert "50-day average" in trend_sentence(add_moving_averages(_prices(60)))
    assert "Not enough" in trend_sentence(add_moving_averages(_prices(10)))


def test_year_high_low_and_figure_traces():
    """High/low come from the shown closes; the figure draws price + averages."""
    history = add_moving_averages(_prices(250))
    high, low = year_high_low(history)
    assert high > low and low == 100.0
    figure = build_price_figure(history, "TEST")
    names = [trace.name for trace in figure.data]
    assert names[:3] == ["Close", "50-day average", "200-day average"]
    assert history is not None and year_high_low(pd.DataFrame({"Close": []})) == (None, None)


def test_trend_labels_and_card_fallbacks():
    """First-to-last change labels trends; the card survives an empty report."""
    assert label_trend([100.0, 120.0]) == "growing"
    assert label_trend([100.0, 90.0]) == "declining"
    assert label_trend([100.0, 102.0]) == "flat"
    assert label_trend([None, 100.0]) == "not enough data"  # missing years never fake a trend
    card = verdict_card_data({"report": {}})
    assert card["top_reasons"] == [] and "No single risk" in card["biggest_risk"]
