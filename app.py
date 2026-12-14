"""Streamlit web app: type a ticker, watch 7 research steps, read a cited report.
Run with: streamlit run app.py
"""
from datetime import datetime

import pandas as pd
import streamlit as st

from constants import FULL_DISCLAIMER, SHORT_BANNER
from persistence.audit_store import clear_all_history, get_audit_trail, get_report_run, list_report_runs
from tools.price_tools import add_moving_averages, get_price_history, trend_sentence
from ui.charts import build_price_figure
from ui.graph_view import build_vertical_graph_html
from ui.learn import render_learn_page
from ui.node_info import NODE_INFO
from ui.runner import (
    ResearchError,
    stream_research_events,
    validate_ticker,
)
from ui.views import (
    METRIC_STYLE,
    STRENGTH_STYLE,
    _format_value,
    build_markdown,
    build_pdf_bytes,
    data_as_of_line,
    leaning_badge,
    sentiment_tone,
    strength_line,
    verdict_card_data,
)

st.set_page_config(page_title="Investment Research Assistant", layout="wide")


def _cached_result(ticker):
    """Session cache: a repeat ticker loads instantly instead of recomputing."""
    return st.session_state.setdefault("result_cache", {}).get(ticker)


def _store_result(result):
    """Remember a finished run for instant repeats and refresh history cache."""
    st.session_state.setdefault("result_cache", {})[result["ticker"]] = result
    st.session_state["active_result"] = result
    _cached_history.clear()

@st.cache_data(ttl=3600)
def _cached_history(limit: int = 20):
    """History list, cached so reopening the page skips the database."""
    return list_report_runs(limit)


@st.cache_data(ttl=3600)
def _cached_saved_run(run_id: str):
    """A saved report, cached so reopening it skips the database."""
    return get_report_run(run_id)


@st.cache_data(ttl=3600)
def _cached_price_history(ticker: str, period: str):
    """Daily closes, cached so switching ranges back and forth stays instant."""
    return get_price_history(ticker, period)


@st.dialog("Before you use this tool")
def render_consent_dialog():
    """First-visit consent: the user must tick the box before running research."""
    st.write(FULL_DISCLAIMER)
    accepted = st.checkbox("I understand this is educational research, not financial advice.")
    if st.button("Accept and continue", disabled=not accepted):
        st.session_state["consent_accepted"] = True  # remembered for this session
        st.rerun()


def require_consent():
    """Block research until consent is accepted; returns True when allowed."""
    if not st.session_state.get("consent_accepted"):
        render_consent_dialog()
        return False
    return True


def render_sidebar():
    """Draw the sidebar: ticker input, examples, run button, advice note."""
    st.sidebar.title("Research")
    page = st.sidebar.radio("Page", ["New research", "History", "How it works"], key="page")

    # Example buttons set a separate key via on_click; the text_input reads that key.
    def set_example(ex):
        st.session_state["ticker_example"] = ex
        st.session_state["auto_run"] = ex

    cols = st.sidebar.columns(3)
    for col, example in zip(cols, ("NVDA", "AAPL", "MSFT")):
        col.button(example, use_container_width=True, on_click=set_example, args=(example,))

    # Text input reads from ticker_example if set, otherwise defaults to NVDA.
    default_ticker = st.session_state.get("ticker_example", "NVDA")
    ticker = st.sidebar.text_input("Stock ticker", value=default_ticker, key="ticker_input", max_chars=10).strip().upper()

    run_clicked = st.sidebar.button("Run research", type="primary", use_container_width=True)
    st.sidebar.caption(SHORT_BANNER)
    return page, ticker, run_clicked


def run_with_progress(ticker):
    """Run the pipeline with live streaming vertical SVG graph updates in a collapsible expander."""
    expander_box = st.expander(f"How this research was made — Researching {ticker}...", expanded=True)
    with expander_box:
        st.caption("Live LangGraph state graph execution")
        graph_holder = st.empty()
        status_holder = st.empty()

    final_result = None
    try:
        for event in stream_research_events(ticker):
            evt_type = event["event"]
            if evt_type in ("start", "node_finish"):
                n_states = event.get("node_states", {})
                rev_cnt = event.get("revision_count", 0)
                prog = event.get("progress", 0.0)
                html = build_vertical_graph_html(n_states, revision_count=rev_cnt, progress=prog)
                graph_holder.markdown(html, unsafe_allow_html=True)
                if evt_type == "node_finish":
                    status_holder.info(f"**{event['node_name']}** complete ({event['duration_s']}s) — {event['preview']}")
                else:
                    status_holder.info(f"Starting pipeline execution for {ticker}...")
            elif evt_type == "complete":
                final_result = event["result"]
                final_result["node_states"] = event["node_states"]
                html = build_vertical_graph_html(event["node_states"], revision_count=event.get("revision_count", 0), progress=1.0)
                graph_holder.markdown(html, unsafe_allow_html=True)
                status_holder.success("Research pipeline complete.")
            elif evt_type == "error":
                status_holder.error(str(event["error"]))
                st.error(str(event["error"]))
                return None
        return final_result
    except ResearchError as error:
        st.error(str(error))
        return None
    except Exception:
        st.error("Something unexpected went wrong. Please try again in a minute.")
        return None


def render_verdict_card(result):
    """The 10-second card: leaning, strength + reasons, top reasons, risk, watch list."""
    report = result.get("report") or {}
    if not report:
        st.info("No summary was generated for this run — see the warnings below.")
        return
    card = verdict_card_data(result)
    icon, label, colour = leaning_badge(report.get("research_leaning"))
    strength_icon, strength_label, strength_colour = STRENGTH_STYLE.get(
        result.get("evidence_strength"), ("", "Unknown", "gray"))
    st.subheader(f"{result.get('company_name')} ({result.get('ticker')}) — {result.get('stock_price') or '—'}")
    badge_cols = st.columns(2)
    badge_cols[0].markdown(f"**Leaning:** :{colour}[{label}]")
    badge_cols[1].markdown(f"**Evidence:** :{strength_colour}[{strength_label}]")
    with st.expander("Why this strength?"):
        for reason in result.get("strength_reasons", []) or ["No reasons recorded."]:
            st.markdown(f"- {reason}")
    st.markdown("**Top 3 reasons**")
    for reason in card["top_reasons"] or ["_None listed._"]:
        st.markdown(f"- {reason}")
    st.markdown(f"**Biggest risk:** {card['biggest_risk']}")
    st.markdown("**What would change this view**")
    for item in card["watch_items"] or ["_None listed._"]:
        st.markdown(f"- {item}")


def render_price_section(ticker):
    """Plotly price chart with range buttons, averages, high/low and a trend line."""
    st.subheader("Price chart")
    choice = st.radio("Range", ["6M", "1Y", "5Y"], horizontal=True, key=f"range_{ticker}")
    period = {"6M": "6mo", "1Y": "1y", "5Y": "5y"}[choice]
    history = _cached_price_history(ticker, period)
    if history is None or history.empty:
        st.warning("Price history unavailable from yfinance for this range.")
        return
    history = add_moving_averages(history)  # MA50/MA200 computed in code
    st.plotly_chart(build_price_figure(history, ticker), use_container_width=True)
    st.caption(trend_sentence(history))  # plain words, no prediction


def render_warnings(result):
    """Show a visible banner for every gap (missing data is warned, never faked)."""
    for warning in result.get("warnings", []):
        st.warning(warning)


def render_disclaimer():
    """Show the full disclaimer text (used at the top and bottom of every report)."""
    st.info(FULL_DISCLAIMER)


def render_summary_tab(result):
    """Company, price, leaning badge, evidence strength with reasons, summary, dates."""
    report = result.get("report") or {}
    icon, label, colour = leaning_badge(report.get("research_leaning"))
    strength_icon, strength_label, strength_colour = STRENGTH_STYLE.get(
        result.get("evidence_strength"), ("", "Unknown", "gray"))
    st.subheader(f"{result.get('company_name')} ({result.get('ticker')})")
    cols = st.columns(3)
    cols[0].metric("Price", result.get("stock_price") or "—")
    cols[1].markdown(f"**Research leaning:** :{colour}[{label}]")
    cols[2].markdown(f"**Evidence:** :{strength_colour}[{strength_label}]")
    st.caption(strength_line(result))  # e.g. "Medium because: filing available, ..."
    st.caption(data_as_of_line(result))
    st.markdown(report.get("summary", "_No summary generated._"))


def render_bull_bear_tab(result):
    """Two columns: bullish points on the left, bearish on the right."""
    report = result.get("report") or {}
    left, right = st.columns(2)
    with left:
        st.subheader("Bullish Factors")
        for point in report.get("bullish", []) or ["_None listed._"]:
            st.markdown(f"- {point}")
    with right:
        st.subheader("Bearish Factors")
        for point in report.get("bearish", []) or ["_None listed._"]:
            st.markdown(f"- {point}")


def render_fundamentals_tab(result):
    """Scorecard grid: icon + verdict word (not colour alone) plus the meaning."""
    metrics = result.get("fundamental_metrics", [])
    if not metrics:
        st.info("No fundamental metrics available for this run.")
        return
    for i in range(0, len(metrics), 3):
        for col, metric in zip(st.columns(3), metrics[i:i + 3]):
            icon, label, colour = METRIC_STYLE.get(metric["verdict"], ("", metric["verdict"], "gray"))
            col.markdown(f"**{metric['name']}** — :{colour}[{label}]")
            col.metric(label="Value", value=_format_value(metric["value"]))
            col.caption(metric["meaning"])
    trends = result.get("financial_trends", [])
    if trends:
        st.subheader("Multi-year trends (code-computed, past only)")
        for trend in trends:
            st.markdown(f"**{trend['series']}** — {trend['trend']}")
            frame = pd.DataFrame({"value": trend["values"]}, index=trend["years"]).dropna()
            if not frame.empty:
                st.line_chart(frame)  # small built-in chart, no extra dependency
    else:
        st.caption("Multi-year trends unavailable for this run.")


def render_sentiment_risks_tab(result):
    """Full sentiment + risk prose with a tone chip."""
    tone = sentiment_tone(result.get("sentiment_analysis"))
    st.subheader(f"Market mood: {tone}")
    st.markdown(result.get("sentiment_analysis") or "_No sentiment analysis generated._")
    st.subheader("Key risks")
    st.markdown(result.get("risk_analysis") or "_No risk analysis generated._")


def render_sources_tab(result):
    """Numbered sources matching the [1], [2] citations, plus filing excerpts."""
    report = result.get("report") or {}
    st.subheader("Cited sources")
    for i, source in enumerate(report.get("sources", []) or ["_No sources._"], 1):
        st.markdown(f"**[{i}]** {source}")
    passages = result.get("retrieved_passages", [])
    if passages:
        st.subheader("Filing excerpts used")
        for passage in passages:
            with st.expander(passage.get("source", "filing")):
                st.write(passage.get("text", ""))


def render_quality_tab(result):
    """Critic score, issues raised, revision count, and anti-hallucination numbers check."""
    critic = result.get("critic") or {}
    numbers = result.get("numbers_check") or {}
    cols = st.columns(4)
    cols[0].metric("Critic score", f"{critic.get('score', '—')}/10")
    cols[1].metric("Verdict", critic.get("verdict", "—"))
    cols[2].metric("Revisions", result.get("revision_count", 0))
    total_n = numbers.get("total", 0)
    ver_n = numbers.get("verified", 0)
    mis_n = numbers.get("mismatched", 0)
    cols[3].metric("Numbers check", f"{ver_n}/{total_n} verified",
                    delta=f"{mis_n} flagged" if mis_n > 0 else None, delta_color="inverse")

    st.subheader("Anti-hallucination numbers check")
    if not numbers or not numbers.get("details"):
        st.info("No key figures extracted for verification.")
    else:
        st.write(f"**Numbers verified:** {ver_n} of {total_n}" +
                 (f" (**{mis_n} flagged mismatch(es)**)" if mis_n > 0 else " (all matched source data)"))
        for detail in numbers.get("details", []):
            status = detail["status"]
            if status == "verified":
                st.markdown(f"- **[Verified] {detail['label']}** (`{detail['data_key']}`): reported `{detail['reported_value']}` — matches source `{detail['source_value']}`")
            elif status == "mismatched":
                st.markdown(f"- **[Mismatch] {detail['label']}** (`{detail['data_key']}`): reported `{detail['reported_value']}`, but source data is `{detail['source_value']}`")
            else:
                st.markdown(f"- **[Pending] {detail['label']}** (`{detail['data_key']}`): reported `{detail['reported_value']}` — `{detail['message']}`")

    st.subheader("Issues raised by reviewer")
    for issue in critic.get("issues", []) or ["_None._"]:
        st.markdown(f"- {issue}")


def render_scenarios_tab(result):
    """Three side-by-side scenario cards: narratives with conditions, never targets."""
    scenarios = (result.get("report") or {}).get("scenarios", [])
    if not scenarios:
        st.info("No scenarios were generated for this run.")
        return
    for col, scenario in zip(st.columns(3), scenarios[:3]):
        col.subheader(scenario.get("name", "Scenario"))
        col.markdown(scenario.get("narrative", ""))
        col.markdown(f"**Needs:** {scenario.get('what_would_need', '')}")
        col.caption(f"Evidence: {scenario.get('evidence', '')}")


def render_audit_tab(result, audit_rows):
    """Table of pipeline steps with durations, plus run warnings."""
    st.subheader(f"Audit trail — run {result.get('run_id')} ({result.get('duration_s')}s)")
    if audit_rows:
        st.dataframe(
            [{"step": row["agent"], "detail": row["message"], "duration_ms": row["duration_ms"]}
             for row in audit_rows],
            use_container_width=True,
        )
    else:
        for line in result.get("audit_log", []):
            st.markdown(f"- {line}")
    if result.get("warnings"):
        st.subheader("Warnings")
        for warning in result["warnings"]:
            st.markdown(f"- {warning}")


def render_downloads(result):
    """Markdown + PDF download buttons and a re-run button."""
    ticker = result.get("ticker")
    cols = st.columns(3)
    cols[0].download_button("Download Markdown", build_markdown(result),
                            file_name=f"{ticker}_report.md", use_container_width=True)
    try:
        pdf_bytes = build_pdf_bytes(result)
        cols[1].download_button("Download PDF", pdf_bytes,
                                file_name=f"{ticker}_report.pdf", use_container_width=True)
    except Exception:
        cols[1].caption("PDF unavailable (install fpdf2).")
    if cols[2].button("Re-run", use_container_width=True):
        st.session_state["result_cache"].pop(ticker, None)  # force a fresh run
        st.session_state["auto_run"] = ticker
        st.rerun()


def render_graph_inspector(result):
    """Render the inspectable interactive graph container after pipeline execution."""
    with st.expander("How this research was made — Interactive SVG Graph & Agent Inspector", expanded=False):
        n_states = result.get("node_states") or {}
        rev_count = result.get("revision_count", 0)
        html = build_vertical_graph_html(n_states, revision_count=rev_count, progress=1.0)
        st.markdown(html, unsafe_allow_html=True)

        st.markdown("---")
        st.subheader("Select an agent node to inspect execution details")

        node_keys = list(NODE_INFO.keys())
        run_key = result.get("run_id", "local")
        selected_node = st.session_state.get(f"selected_node_{run_key}", node_keys[0])

        btn_cols = st.columns(len(node_keys))
        for col, key in zip(btn_cols, node_keys):
            info = NODE_INFO[key]
            st_val = n_states.get(key, {}).get("status", "done")
            icon = "✓" if st_val in ("done", "warning") else "●"
            short_label = info["title"].split(". ")[1]
            btn_type = "primary" if key == selected_node else "secondary"
            if col.button(f"{icon} {short_label}", key=f"btn_{key}_{run_key}", type=btn_type, use_container_width=True):
                st.session_state[f"selected_node_{run_key}"] = key
                st.rerun()

        info = NODE_INFO[selected_node]
        n_info = n_states.get(selected_node, {})
        preview_fn = info.get("get_preview", lambda r: n_info.get("preview", "Completed"))
        preview_text = preview_fn(result)

        st.markdown(f"### {info['title']}")
        st.info(f"**Role:** {info['role']}")

        c1, c2 = st.columns(2)
        with c1:
            st.markdown(f"**Source File:** `{info['file']}`")
            st.markdown(f"**Execution Status:** `{n_info.get('status', 'done').title()}` ({n_info.get('duration_s', 0.0)}s)")
            st.markdown(f"**State Input (Reads):** {', '.join(f'`{r}`' for r in info['reads'])}")
        with c2:
            st.markdown(f"**State Output (Writes):** {', '.join(f'`{w}`' for w in info['writes'])}")
            st.markdown(f"**Data Produced:** `{preview_text}`")



def render_report(result, audit_rows):
    """Full report view: banner, disclaimer at bottom, downloads, then the 7 tabs."""
    render_warnings(result)
    render_verdict_card(result)  # the 10-second card sits above the detailed tabs

    render_downloads(result)
    render_graph_inspector(result)  # Collapsible interactive graph inspector
    tabs = st.tabs(["Summary", "Bullish vs Bearish", "Fundamentals",
                    "Sentiment & Risks", "Sources", "Scenarios", "Quality check", "Audit trail"])
    with tabs[0]:
        render_summary_tab(result)
        render_price_section(result.get("ticker"))
    with tabs[1]:
        render_bull_bear_tab(result)
    with tabs[2]:
        render_fundamentals_tab(result)
    with tabs[3]:
        render_sentiment_risks_tab(result)
    with tabs[4]:
        render_sources_tab(result)
    with tabs[5]:
        render_scenarios_tab(result)
    with tabs[6]:
        render_quality_tab(result)
    with tabs[7]:
        render_audit_tab(result, audit_rows)
    render_disclaimer()  # disclaimer repeated at the bottom of every report


def research_page(ticker, run_clicked):
    """New-research page: run on demand, show cached repeats instantly."""
    st.info(SHORT_BANNER)  # permanent banner at the top of the main page
    if not require_consent():
        st.write("Accept the notice above to run research.")
        return
    auto_run = st.session_state.pop("auto_run", None)
    want = auto_run or (ticker if run_clicked else None)
    if want:
        try:
            want = validate_ticker(want)
        except ResearchError as error:
            st.error(str(error))
            return
        cached = _cached_result(want)
        if cached and not run_clicked:
            st.info(f"Showing saved result for {want} — press Run research for a fresh run.")
            st.session_state["active_result"] = cached
            render_report(cached, get_audit_trail(cached["run_id"]))
        else:
            result = run_with_progress(want)
            if result:
                _store_result(result)
                st.session_state["active_result"] = result
                st.rerun()
    elif "active_result" in st.session_state and st.session_state["active_result"]:
        render_report(st.session_state["active_result"], get_audit_trail(st.session_state["active_result"]["run_id"]))
    elif _cached_result(ticker):
        res = _cached_result(ticker)
        st.session_state["active_result"] = res
        render_report(res, get_audit_trail(res["run_id"]))
    else:
        st.title("Investment Research Assistant")
        st.markdown("Type a ticker in the sidebar (or try **NVDA**, **AAPL**, **MSFT**) and press **Run research**. "
                    "You will get an evidence summary with a Positive/Mixed/Cautious leaning, "
                    "fundamentals, risks and sources — educational research, not advice.")


def history_page():
    """Past runs from SQLite: ticker, date, leaning — click to reopen or clear database."""
    st.title("Past research runs")
    h_col1, h_col2 = st.columns([3, 1])
    with h_col2:
        if st.button("Clear All History", type="secondary", use_container_width=True):
            clear_all_history()
            st.session_state.pop("result_cache", None)
            st.session_state.pop("active_result", None)
            _cached_history.clear()
            st.success("Database cleared!")
            st.rerun()

    runs = _cached_history()
    if not runs:
        st.info("No past runs yet. History database is empty.")
        return
    labels = {f"{r['ticker']} — {datetime.fromtimestamp(r['finished_at']).strftime('%Y-%m-%d %H:%M')} "
              f"— {r['research_leaning'] or 'no leaning'} ({r['evidence_strength']})": r["run_id"] for r in runs}
    choice = st.selectbox("Open a past run", list(labels))
    if choice:
        result, audit_rows = _cached_saved_run(labels[choice])
        if result:
            st.session_state["active_result"] = result
            render_report(result, audit_rows)
        else:
            st.error("That saved run could not be loaded.")


page, ticker, run_clicked = render_sidebar()
if page == "History":
    history_page()
elif page == "How it works":
    render_learn_page()
else:
    research_page(ticker, run_clicked)


