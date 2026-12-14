"""Judges news + filing sentiment. Reads the shared retrieved context.
Never re-runs retrieval: that already happened once in retrieval_agent.
"""
import time

from persistence.audit_store import save_audit
from utils.llm import ask_llm


def sentiment_analyst(state):
    """Ask the LLM for overall sentiment from headlines and filing context."""
    started = time.time()
    lines = [f"- {item.get('title', '')} ({item.get('source', '')}) {item.get('link', '')}"
             for item in state.news] or ["(no headlines available)"]

    prompt = f"""
You are a financial sentiment analyst. Use ONLY the material below; do not invent facts.

News headlines for {state.ticker}:
{chr(10).join(lines)}

Filing context:
{state.retrieved_context or '(no filing context)'}

Return:
1. overall sentiment (positive / mixed / negative)
2. management confidence
3. investor outlook
4. short reasoning
"""
    try:
        state.sentiment_analysis = ask_llm(prompt)
    except Exception as error:
        state.sentiment_analysis = ""  # LLM down: keep empty, warn visibly
        state.warnings.append(f"Sentiment analysis failed: {error}.")

    state.audit_log.append("Sentiment Analyst completed")
    save_audit("sentiment_analyst", "Completed sentiment analysis",
               run_id=state.run_id, ticker=state.ticker,
               duration_ms=int((time.time() - started) * 1000))
    return state
