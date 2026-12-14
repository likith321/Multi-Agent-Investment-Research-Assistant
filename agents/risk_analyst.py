"""Lists the main investment risks using filing context + sentiment.
Warns instead of guessing when the LLM or the filing is unavailable.
"""
import time

from persistence.audit_store import save_audit
from utils.llm import ask_llm


def risk_analyst(state):
    """Ask the LLM for top risks grounded in the retrieved filing passages."""
    started = time.time()
    prompt = f"""
You are a financial risk analyst. Use ONLY the material below; do not invent facts.

Company: {state.company_name} ({state.ticker})

Relevant filing context:
{state.retrieved_context or '(no filing context)'}

Sentiment so far:
{state.sentiment_analysis or '(none)'}

Consider: macroeconomic, competition, regulation, market and operational risks.
Return: 1. top risks 2. severity of each 3. one-line explanation each.
"""
    try:
        state.risk_analysis = ask_llm(prompt)
    except Exception as error:
        state.risk_analysis = ""
        state.warnings.append(f"Risk analysis failed: {error}.")

    state.audit_log.append("Risk Analyst completed")
    save_audit("risk_analyst", "Completed risk analysis",
               run_id=state.run_id, ticker=state.ticker,
               duration_ms=int((time.time() - started) * 1000))
    return state
