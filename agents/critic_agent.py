"""Reviews the draft report and returns a strict APPROVED/REVISE verdict.
Parses the LLM reply as JSON (one retry), but never touches revision_count:
counting revisions is the report writer's job, not the critic's.
"""
import json
import time

from persistence.audit_store import save_audit
from state.research_state import CriticOutput
from utils.llm import ask_llm


def parse_critic_json(raw_text: str):
    """Parse and validate a critic reply into {score, issues, verdict}."""
    cleaned = raw_text.strip()
    if cleaned.startswith("```"):  # LLMs love wrapping JSON in fences
        cleaned = cleaned.strip("`").replace("json", "", 1).strip()
    return CriticOutput.model_validate(json.loads(cleaned)).model_dump()


def critic_agent(state):
    """Score the draft report and store the parsed verdict + issues."""
    started = time.time()
    report_text = json.dumps(state.final_report) if state.final_report else "(no report generated)"

    numbers_check_str = json.dumps(state.numbers_check) if state.numbers_check else "(none)"
    prompt = f"""
You are a senior investment research reviewer. Check the report for: clarity,
completeness, reasoning quality, risk coverage, any invented facts, any
investment advice or commands (e.g. "you should buy"), and any invented price
targets or probabilities — scenarios must stay narrative. Evidence summaries must
describe the data, never tell the reader what to do.

REPORT:
{report_text}

NUMBERS CHECK STATUS:
{numbers_check_str}

Return ONLY valid JSON with exactly these keys:
{{"score": 0-10, "issues": ["..."], "verdict": "APPROVED or REVISE"}}
"""
    try:
        raw = ask_llm(prompt, temperature=0.0)  # deterministic: same report, same verdict shape
        try:
            parsed = parse_critic_json(raw)
        except Exception as first_error:  # one retry: show the exact error, demand clean JSON
            raw = ask_llm("Your last reply was not valid JSON for keys "
                          '{"score": 0-10, "issues": [...], "verdict": "APPROVED or REVISE"}. '
                          f"Error was: {first_error}. Reply with ONLY the JSON object, no other text.")
            parsed = parse_critic_json(raw)
    except Exception as error:
        parsed = {"score": 5, "issues": [f"Critic output unparseable ({error}); draft accepted as-is."],
                  "verdict": "APPROVED"}
        state.warnings.append(f"Critic failed, accepting draft: {error}.")

    # If numbers check found mismatches, ensure they are appended to critic issues
    if state.numbers_check.get("mismatched", 0) > 0:
        mismatched_details = [f"Numbers check mismatch: {d['label']} (reported {d['reported_value']} vs source {d['source_value']})"
                              for d in state.numbers_check.get("details", []) if d.get("status") == "mismatched"]
        for detail in mismatched_details:
            if detail not in parsed["issues"]:
                parsed["issues"].append(detail)
        if parsed["verdict"] == "APPROVED" and state.revision_count < 2:
            parsed["verdict"] = "REVISE"

    state.critic_json = parsed
    state.critic_review = f"Score {parsed['score']}/10, verdict {parsed['verdict']}: " + "; ".join(parsed["issues"])
    state.critic_issues = parsed["issues"]  # report_writer reads these on a REVISE loop

    state.audit_log.append(f"Critic Agent completed: {parsed['verdict']}")
    save_audit("critic_agent", f"Score {parsed['score']}/10 verdict {parsed['verdict']}",
               run_id=state.run_id, ticker=state.ticker,
               duration_ms=int((time.time() - started) * 1000))
    return state
