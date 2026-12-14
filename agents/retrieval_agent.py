"""Runs retrieval exactly once per pipeline run over the 10-K filing.
Later agents (e.g. sentiment) reuse state.retrieved_context instead of re-running it.
"""
import time
from datetime import datetime, timezone

from persistence.audit_store import save_audit
from retrieval.retrieval_pipeline import retrieve_context


def retrieval_agent(state):
    """Fetch filing passages once and store text + sources + any warning."""
    started = time.time()
    query = f"{state.company_name or state.ticker}: business outlook, growth drivers, financial performance and risk factors"
    result = retrieve_context(state.ticker, query, run_id=state.run_id or "local")

    state.retrieved_context = result["context"]
    state.retrieved_passages = result["passages"]
    state.filing_date = result.get("filing_date", "")
    state.filing_downloaded_at = result.get("filing_downloaded_at", "")
    state.source_statuses = {
        **state.source_statuses,
        "filing": {"source": "sec_edgar", "status": "ok" if result["passages"] else "unavailable",
                   "fetched_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                   "message": result.get("warning", "")},
    }
    if result["warning"]:
        state.warnings.append(f"Retrieval: {result['warning']}")

    state.audit_log.append("Retrieval Agent completed")
    save_audit("retrieval_agent", f"Retrieved {len(result['passages'])} filing passages",
               run_id=state.run_id, ticker=state.ticker,
               duration_ms=int((time.time() - started) * 1000))
    return state
