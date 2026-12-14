"""Entry point: runs the research pipeline for one ticker (default NVDA).
Prints the cited report, any warnings, and the audit trail for this run.
"""
import argparse
import json
import time
import uuid

from orchestration.graph import app
from persistence.audit_store import get_audit_trail


def main():
    """Parse the ticker, run the graph, and print report + warnings + audit."""
    parser = argparse.ArgumentParser(description="Research one stock ticker.")
    parser.add_argument("ticker", nargs="?", default="NVDA", help="Stock ticker (default NVDA)")
    ticker = parser.parse_args().ticker.upper()
    run_id = uuid.uuid4().hex[:8]
    started = time.time()

    result = app.invoke(
        {"ticker": ticker, "run_id": run_id},
        config={"configurable": {"thread_id": f"{ticker}_{run_id}"}},
    )
    # Grade strength in code, same as the web app does (the LLM never scores itself).
    from tools.evidence_strength import grade_evidence

    final = dict(result)
    grading = grade_evidence(
        filing_available=bool(final.get("retrieved_passages")),
        news_items=final.get("news") or [],
        price_available=final.get("stock_price") is not None,
        critic_score=(final.get("critic_json") or {}).get("score"),
        numbers_check=final.get("numbers_check"),
    )
    final["evidence_strength"] = grading["strength"]
    final["strength_reasons"] = grading["reasons"]
    final["final_report"]["evidence_strength"] = grading["strength"]
    final["final_report"]["strength_reasons"] = grading["reasons"]
    result = final
    print(f"\nRun {run_id} for {ticker} took {time.time() - started:.1f}s\n")

    print("FINAL REPORT\n")
    print(json.dumps(result.get("final_report", {}), indent=2))
    print(f"\nEvidence strength: {grading['strength']} because: {', '.join(grading['reasons'])}")

    if result.get("warnings"):
        print("\nWARNINGS (data was missing, nothing was invented):\n")
        for warning in result["warnings"]:
            print(f"- {warning}")

    print("\nAUDIT LOG\n")
    for log in result.get("audit_log", []):
        print(f"- {log}")
    print(f"\nAudit trail rows for run {run_id}: {len(get_audit_trail(run_id))}")


if __name__ == "__main__":
    main()
