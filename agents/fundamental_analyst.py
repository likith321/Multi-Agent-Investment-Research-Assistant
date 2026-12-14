"""Scores fundamentals with transparent good/neutral/weak rules.
Each metric keeps its name, value, verdict and a one-line plain-English meaning.
"""
import time

from persistence.audit_store import save_audit
from tools.finance_tools import score_all_metrics


def fundamental_analyst(state):
    """Score raw fundamentals and write a short plain-English summary."""
    started = time.time()
    state.fundamental_metrics = score_all_metrics(state.fundamentals)

    counts = {"good": 0, "neutral": 0, "weak": 0, "no data": 0}
    for metric in state.fundamental_metrics:
        counts[metric["verdict"]] += 1
    # A one-line tally the report writer can quote directly.
    state.fundamentals["analysis"] = (
        f"Scored {len(state.fundamental_metrics)} metrics: "
        f"{counts['good']} good, {counts['neutral']} neutral, "
        f"{counts['weak']} weak, {counts['no data']} without data."
    )

    state.audit_log.append("Fundamental Analyst completed")
    save_audit("fundamental_analyst", state.fundamentals["analysis"],
               run_id=state.run_id, ticker=state.ticker,
               duration_ms=int((time.time() - started) * 1000))
    return state
