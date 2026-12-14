"""Runs the research pipeline with live per-step progress (no Streamlit in here).
The app passes an on_step callback; this module stays UI-free so it is easy to test.
"""
import re
import time
import uuid

from orchestration.graph import app
from persistence.audit_store import get_audit_trail, save_report_run
from tools.evidence_strength import describe_news_dates, grade_evidence

# Friendly words for each graph node, shown in the UI while running.
STEP_INFO = [
    ("data_gatherer", "Gathering market data", "Collecting price data and the latest headlines..."),
    ("retrieval_agent", "Reading the 10-K", "Reading the company's latest 10-K for risks..."),
    ("fundamental_analyst", "Scoring fundamentals", "Scoring valuation and financial health..."),
    ("sentiment_analyst", "Reading market mood", "Gauging market mood from the news..."),
    ("risk_analyst", "Checking risks", "Hunting for business and market risks..."),
    ("report_writer", "Writing your report", "Writing your cited report..."),
    ("critic_agent", "Reviewing quality", "Reviewing the report for quality..."),
]
STEP_LABELS = {node: (title, desc) for node, title, desc in STEP_INFO}


class ResearchError(Exception):
    """A failure already translated into friendly, non-technical words."""


def validate_ticker(raw: str):
    """Clean and check a ticker symbol, or raise a friendly error."""
    ticker = (raw or "").strip().upper()
    if not ticker:
        raise ResearchError("Type a stock ticker first, e.g. NVDA.")
    # Letters, digits, dots and dashes only (covers BRK.B, BTC-USD style symbols).
    if not re.fullmatch(r"[A-Z0-9.\-]{1,10}", ticker) or not re.search(r"[A-Z]", ticker):
        raise ResearchError(f"'{raw.strip()}' doesn't look like a stock ticker. Use letters only, e.g. NVDA.")
    return ticker


def _check_api_key():
    """Fail fast with a helpful message when no valid LLM API key is set."""
    from utils.llm import _get_provider_and_key

    try:
        _get_provider_and_key()
    except Exception:
        raise ResearchError("AI service is not configured. Contact the application administrator.")


def _friendly_error(ticker: str, error: Exception):
    """Translate technical failures into plain words. Never leaks a stack trace."""
    text = str(error)
    if "CONSUMER_SUSPENDED" in text or "suspended" in text.lower():
        return ResearchError("Your Google Gemini API key has been suspended by Google. Please generate a new key at aistudio.google.com and update GEMINI_API_KEY in your .env file.")
    if "401" in text or "invalid_api_key" in text or "api_key" in text.lower() or "INVALID_ARGUMENT" in text:
        return ResearchError("Your API key was rejected. Check GEMINI_API_KEY or GROQ_API_KEY in your .env file.")

    if "413" in text or "tpm" in text.lower() or "tokens per minute" in text.lower():
        return ResearchError("API per-minute token limit reached (TPM). Wait 30 seconds, then press Run again.")
    if "429" in text or "rate_limit" in text.lower() or "RESOURCE_EXHAUSTED" in text:
        if "day" in text.lower() or "tpd" in text.lower() or "tokens per day" in text.lower():
            return ResearchError("Daily LLM token limit reached. Wait a bit or switch keys in .env.")
        return ResearchError("LLM rate limit hit. Wait a minute, then press Run again.")
    if "503" in text or "over capacity" in text.lower() or "UNAVAILABLE" in text:
        return ResearchError("The LLM model service is busy right now. Wait a minute, then press Run again.")
    if "404" in text or "model_not_found" in text or "NOT_FOUND" in text:
        return ResearchError("The requested LLM model is unavailable. Check model configuration in .env.")
    return ResearchError(f"Research for {ticker} failed ({text[:150]}). Try again in a minute.")



def build_graph_dot(node_states: dict, revision_count: int = 0) -> str:
    """Build a Graphviz DOT string reflecting the real graph structure and live node states."""
    dot = [
        "digraph LangGraph {",
        '    rankdir="LR";',
        '    bgcolor="transparent";',
        '    node [shape=box, style="filled,rounded", fontname="sans-serif", fontsize=10];',
        '    edge [fontname="sans-serif", fontsize=9];',
    ]

    nodes_info = [
        ("data_gatherer", "1. Data Gatherer"),
        ("retrieval_agent", "2. Retrieval Agent"),
        ("fundamental_analyst", "3. Fundamental Analyst"),
        ("sentiment_analyst", "4. Sentiment Analyst"),
        ("risk_analyst", "5. Risk Analyst"),
        ("report_writer", "6. Report Writer"),
        ("critic_agent", "7. Critic Agent"),
    ]

    for node_id, label in nodes_info:
        info = node_states.get(node_id, {})
        status = info.get("status", "waiting")
        duration = info.get("duration_s", 0.0)

        if status == "done":
            fill, color, font = "#064e3b", "#10b981", "white"
            badge = f"Done ({duration:.1f}s)"
        elif status == "running":
            fill, color, font = "#1e3a8a", "#3b82f6", "white"
            badge = "Running..."
        elif status == "warning":
            fill, color, font = "#78350f", "#f59e0b", "white"
            badge = f"Warning ({duration:.1f}s)"
        else:  # waiting
            fill, color, font = "#1f2937", "#4b5563", "#9ca3af"
            badge = "Waiting"

        display_label = f"{label}\\n{badge}"
        dot.append(f'    {node_id} [label="{display_label}", fillcolor="{fill}", color="{color}", fontcolor="{font}"];')

    # Parallel edges matching graph.py
    dot.append("    data_gatherer -> retrieval_agent;")
    dot.append("    retrieval_agent -> fundamental_analyst;")
    dot.append("    retrieval_agent -> sentiment_analyst;")
    dot.append("    retrieval_agent -> risk_analyst;")
    dot.append("    fundamental_analyst -> report_writer;")
    dot.append("    sentiment_analyst -> report_writer;")
    dot.append("    risk_analyst -> report_writer;")
    dot.append("    report_writer -> critic_agent;")

    # Conditional Critic Loop Edges
    if revision_count > 0:
        dot.append(f'    critic_agent -> report_writer [label=" REVISE ({revision_count}x) ", color="#f59e0b", style="dashed", penwidth=2.0];')
    else:
        dot.append('    critic_agent -> report_writer [label=" REVISE ", color="#6b7280", style="dashed"];')

    dot.append('    critic_agent -> end [label=" APPROVED ", color="#10b981"];')
    dot.append("    end [shape=ellipse, fillcolor='#065f46', fontcolor='white', label='Done'];")
    dot.append("}")

    return "\n".join(dot)


def _get_node_preview(node_name: str, node_output: dict, state_values: dict) -> str:
    """Generate a short 1-line preview string for each agent's output."""
    if node_name == "data_gatherer":
        price = state_values.get("stock_price")
        n_news = len(state_values.get("news", []))
        return f"Price: ${price} | Headlines: {n_news}"
    if node_name == "retrieval_agent":
        passages = len(state_values.get("retrieved_passages", []))
        return f"Passages retrieved: {passages}"
    if node_name == "fundamental_analyst":
        metrics = len(state_values.get("fundamental_metrics", []))
        return f"Metrics scored: {metrics}"
    if node_name == "sentiment_analyst":
        text = state_values.get("sentiment_analysis", "")
        return (text[:60] + "...") if text else "Sentiment evaluated"
    if node_name == "risk_analyst":
        text = state_values.get("risk_analysis", "")
        return (text[:60] + "...") if text else "Risks analyzed"
    if node_name == "report_writer":
        leaning = (state_values.get("final_report") or {}).get("research_leaning", "")
        return f"Report drafted (leaning: {leaning})"
    if node_name == "critic_agent":
        critic = state_values.get("critic_json") or {}
        score = critic.get("score", "—")
        verdict = critic.get("verdict", "—")
        return f"Score {score}/10 ({verdict})"
    return "Completed"


def _build_final_result(ticker: str, run_id: str, final: dict, started: float) -> dict:
    """Construct and store the final result dict."""
    result = {
        "run_id": run_id,
        "ticker": ticker,
        "company_name": final.get("company_name") or ticker,
        "stock_price": final.get("stock_price"),
        "data_as_of": final.get("data_as_of") or "",
        "filing_date": final.get("filing_date") or "",
        "filing_downloaded_at": final.get("filing_downloaded_at") or "",
        "source_statuses": final.get("source_statuses") or {},
        "news_date_range": describe_news_dates(final.get("news") or []),
        "report": final.get("final_report") or {},
        "fundamental_metrics": final.get("fundamental_metrics") or [],
        "sentiment_analysis": final.get("sentiment_analysis") or "",
        "risk_analysis": final.get("risk_analysis") or "",
        "news": final.get("news") or [],
        "retrieved_passages": final.get("retrieved_passages") or [],
        "financial_trends": final.get("financial_trends") or [],
        "warnings": final.get("warnings") or [],
        "audit_log": final.get("audit_log") or [],
        "critic": final.get("critic_json") or {},
        "numbers_check": final.get("numbers_check") or {},
        "revision_count": final.get("revision_count") or 0,
        "duration_s": round(time.time() - started, 1),
    }
    grading = grade_evidence(
        filing_available=bool(result["retrieved_passages"]),
        news_items=result["news"],
        price_available=result["stock_price"] is not None,
        critic_score=(result["critic"] or {}).get("score"),
        numbers_check=result["numbers_check"],
    )
    result["evidence_strength"] = grading["strength"]
    result["strength_reasons"] = grading["reasons"]
    result["report"]["evidence_strength"] = grading["strength"]
    result["report"]["strength_reasons"] = grading["reasons"]
    if not result["report"] and not result["warnings"]:
        raise ResearchError(f"No data found for {ticker}. Check the symbol and try again.")
    save_report_run(result, get_audit_trail(run_id))
    return result


def stream_research_events(ticker: str):
    """Yield step events as the graph streams, including status, node previews, and durations."""
    ticker = validate_ticker(ticker)
    _check_api_key()
    run_id = uuid.uuid4().hex[:8]
    started = time.time()
    config = {"configurable": {"thread_id": f"{ticker}_{run_id}"}}

    node_order = ["data_gatherer", "retrieval_agent", "fundamental_analyst",
                  "sentiment_analyst", "risk_analyst", "report_writer", "critic_agent"]
    node_states = {name: {"status": "waiting", "duration_s": 0.0, "preview": "", "output": None} for name in node_order}

    yield {
        "event": "start",
        "ticker": ticker,
        "run_id": run_id,
        "node_states": node_states,
        "progress": 0.0,
        "active_node": "data_gatherer",
        "revision_count": 0,
    }

    step_count = 0
    total_steps = len(node_order)

    try:
        for chunk in app.stream({"ticker": ticker, "run_id": run_id}, config=config, stream_mode="updates"):
            for node_name, node_output in chunk.items():
                if node_name in node_states:
                    # Parallel event arrival gaps are not agent runtimes.
                    # Agents record their own elapsed time before returning.
                    # Use the latest entry so revision attempts are timed separately.
                    audit_rows = get_audit_trail(run_id)
                    latest_audit = next(
                        (row for row in reversed(audit_rows) if row["agent"] == node_name),
                        None,
                    )
                    duration = round(latest_audit["duration_ms"] / 1000, 2) if latest_audit else 0.0
                    step_count += 1

                    current_state = app.get_state(config).values
                    rev_count = current_state.get("revision_count", 0)
                    warnings = current_state.get("warnings", [])

                    status = "done"
                    if node_name == "retrieval_agent" and any("Retrieval:" in w for w in warnings):
                        status = "warning"
                    elif node_name == "data_gatherer" and any("unavailable" in w for w in warnings):
                        status = "warning"

                    preview = _get_node_preview(node_name, node_output, current_state)
                    node_states[node_name] = {
                        "status": status,
                        "duration_s": duration,
                        "preview": preview,
                        "output": node_output,
                    }

                    progress = min(1.0, step_count / total_steps)

                    yield {
                        "event": "node_finish",
                        "node_name": node_name,
                        "node_states": node_states,
                        "progress": progress,
                        "active_node": node_name,
                        "revision_count": rev_count,
                        "duration_s": duration,
                        "preview": preview,
                    }

        final_values = app.get_state(config).values
        result = _build_final_result(ticker, run_id, final_values, started)

        yield {
            "event": "complete",
            "result": result,
            "node_states": node_states,
            "progress": 1.0,
            "revision_count": final_values.get("revision_count", 0),
        }

    except Exception as error:
        yield {
            "event": "error",
            "error": _friendly_error(ticker, error),
            "node_states": node_states,
        }


def run_research(ticker: str, on_step=None):
    """Run the pipeline synchronously and return the result dict."""
    result = None
    for event in stream_research_events(ticker):
        if event["event"] == "node_finish":
            if on_step:
                on_step(event["node_name"])
        elif event["event"] == "complete":
            result = event["result"]
        elif event["event"] == "error":
            raise event["error"]
    return result
