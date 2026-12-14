"""Plotly price chart: closes with 50/200-day averages and 52-week markers.
Takes a plain DataFrame, so it is testable without Streamlit or network.
"""
import plotly.graph_objects as go


def build_price_figure(history, ticker: str):
    """Build the price figure: close line, MA50/MA200, high/low dotted lines."""
    closes = history["Close"].dropna()
    figure = go.Figure()
    figure.add_trace(go.Scatter(x=closes.index, y=closes.values, mode="lines", name="Close"))
    if "MA50" in history.columns:
        short = history["MA50"].dropna()
        figure.add_trace(go.Scatter(x=short.index, y=short.values, mode="lines", name="50-day average"))
    long = history["MA200"].dropna() if "MA200" in history.columns else closes[:0]
    if not long.empty:
        figure.add_trace(go.Scatter(x=long.index, y=long.values, mode="lines", name="200-day average"))
    high, low = float(closes.max()), float(closes.min())
    # Dotted lines: highest/lowest close in the shown history, labelled as such.
    figure.add_hline(y=high, line_dash="dot", annotation_text=f"High {high:.2f}")
    figure.add_hline(y=low, line_dash="dot", annotation_text=f"Low {low:.2f}")
    figure.update_layout(title=f"{ticker} price", xaxis_title="Date", yaxis_title="Price",
                          height=420, margin=dict(l=10, r=10, t=50, b=10))
    return figure
