"""Writes the final evidence summary as validated JSON with numbered citations.
Describes what the evidence suggests (Positive/Mixed/Cautious leaning, never advice).
Every revision counts here (revision_count lives in the report path, not the critic).
Critic issues from a REVISE verdict are pasted into the next prompt so feedback is used.
"""
import json
import time

from persistence.audit_store import save_audit
from state.research_state import ReportOutput
from tools.numbers_check import verify_figures
from utils.llm import ask_llm


def _numbered_sources(news, passages):
    """Build the [1], [2]... source list: filing passages first, then news links."""
    sources = [p["source"] for p in passages]
    sources += [f"{item.get('title', '')} - {item.get('link', '')}" for item in news if item.get("link")]
    return sources


def parse_report_json(raw_text: str, fallback_sources):
    """Parse and validate the LLM's report JSON (strips code fences first)."""
    cleaned = raw_text.strip()
    if cleaned.startswith("```"):  # LLMs love wrapping JSON in fences
        cleaned = cleaned.strip("`").replace("json", "", 1).strip()
    data = ReportOutput.model_validate(json.loads(cleaned)).model_dump()
    # Sources always come from the real evidence list, so [n] citations map correctly.
    data["sources"] = fallback_sources
    return data


def report_writer(state):
    """Generate the cited report JSON, retrying once when parsing fails."""
    started = time.time()
    state.revision_count += 1  # each report pass counts, capped at 2 by the router

    metric_lines = [f"- {m['name']}: {m['value']} ({m['verdict']}) - {m['meaning']}"
                    for m in state.fundamental_metrics] or ["(no scored metrics)"]
    trend_lines = [f"- {t['series']} ({'-'.join(str(y) for y in t['years'])}): "
                   f"{t['trend']} — values {', '.join(str(round(v, 2)) if v is not None else 'n/a' for v in t['values'])}"
                   for t in state.financial_trends] or ["(no multi-year trends)"]
    news_lines = [f"- {item.get('title', '')} ({item.get('source', '')}) {item.get('link', '')}"
                  for item in state.news] or ["(no headlines)"]
    sources = _numbered_sources(state.news, state.retrieved_passages)
    source_lines = [f"[{i}] {s}" for i, s in enumerate(sources, 1)] or ["(no sources)"]
    feedback = ""
    if state.critic_issues:  # a previous REVISE: show the exact issues to fix
        feedback = "The reviewer asked for these fixes:\n- " + "\n- ".join(state.critic_issues)

    context_excerpt = (state.retrieved_context or "(none)")[:2500]
    sentiment_excerpt = (state.sentiment_analysis or "(none)")[:1000]
    risk_excerpt = (state.risk_analysis or "(none)")[:1000]

    prompt = f"""
You are a senior investment researcher writing an educational evidence summary.
Use ONLY the evidence below; do not invent facts. Describe what the data suggests
("the data suggests...", "the evidence points to...") and NEVER tell anyone what to
do with their money — no "you should buy/sell/hold" or any other command.
Every key claim needs a numbered citation like [1] or [2] matching the SOURCES list.

TICKER: {state.ticker} ({state.company_name}), price {state.stock_price}
FUNDAMENTALS:
{chr(10).join(metric_lines)}
MULTI-YEAR TRENDS (code-computed, oldest to newest year):
{chr(10).join(trend_lines)}
NEWS:
{chr(10).join(news_lines)}
FILING PASSAGES:
{context_excerpt}
SENTIMENT: {sentiment_excerpt}
RISKS: {risk_excerpt}
SOURCES:
{chr(10).join(source_lines)}
{feedback}

Return ONLY valid JSON with exactly these keys (keep it short so the reply finishes):
{{"summary": "under 150 words, evidence-describing tone, no advice",
  "bullish": ["3-6 one-sentence evidence points"], "bearish": ["3-6 one-sentence evidence points"],
  "research_leaning": "Positive|Mixed|Cautious (your read of the evidence as a whole)",
  "top_reasons": ["exactly 3 one-sentence evidence points, each ending with its citation like [2]"],
  "biggest_risk": "one line: the single most important risk, with citation",
  "watch_items": ["2-3 concrete things to watch, each tied to the evidence: a metric crossing a "
    "level, an event type from the filing, or a news type — never generic filler like "
    "'watch the market'"],
  "scenarios": [{{"name": "Bull", "narrative": "2-3 sentences on how things go well",
    "what_would_need": "concrete conditions required", "evidence": "cited support like [1] ..."}},
    {{"name": "Base", ...}}, {{"name": "Bear", ...}}],
  "key_figures": [{{"label": "Trailing P/E", "value": 25.4, "data_key": "trailing_pe"}}]}}
Rules for key_figures: extract every specific numerical metric cited in your text. Map data_key
to one of: trailing_pe, forward_pe, peg_ratio, price_to_book, profit_margin, revenue_growth,
debt_to_equity, free_cash_flow, stock_price.
Rules for scenarios: narratives only — NEVER invent price targets, percentages or
probabilities the evidence cannot support.
The pipeline attaches the numbered sources list, evidence strength and disclaimer itself.
"""
    try:
        raw = ask_llm(prompt, temperature=0.0)  # deterministic: same evidence, same shape
        try:
            state.final_report = parse_report_json(raw, sources)
        except Exception:  # one retry: show the error and demand clean JSON
            raw_retry = ask_llm("Your last reply was not valid JSON. Reply with ONLY the JSON object, no other text.\n" + raw[:2000])
            state.final_report = parse_report_json(raw_retry, sources)
        state.sources = state.final_report["sources"]
        # Run anti-hallucination numbers check against raw source data
        state.numbers_check = verify_figures(state.final_report, state.fundamentals)
        if state.numbers_check.get("mismatched", 0) > 0:
            mismatches = [f"{d['label']} reported as {d['reported_value']} but source is {d['source_value']}"
                          for d in state.numbers_check["details"] if d["status"] == "mismatched"]
            state.warnings.append(f"Numbers check flagged {state.numbers_check['mismatched']} mismatch(es): " + "; ".join(mismatches))
    except Exception as error:
        state.final_report = {}
        state.warnings.append(f"Report generation failed: {error}.")

    state.audit_log.append(f"Report Writer completed (revision {state.revision_count})")
    save_audit("report_writer", f"Generated final report (revision {state.revision_count})",
               run_id=state.run_id, ticker=state.ticker,
               duration_ms=int((time.time() - started) * 1000))
    return state
