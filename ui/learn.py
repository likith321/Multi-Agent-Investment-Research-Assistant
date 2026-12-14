"""The 'How it works' learner page: pipeline diagram, agent cards, RAG explainer, glossary.
Pure content + rendering; no pipeline logic lives here.
"""
import streamlit as st

# What each agent reads and writes. Keep in sync with agents/*.py and ui/node_info.py.
AGENT_CARDS = [
    ("1. Data Gatherer", "agents/data_gatherer.py",
     "Fetches the share price, raw fundamentals and news headlines.",
     "ticker", "company_name, stock_price, fundamentals, news (+ warnings if a source fails)"),
    ("2. Retrieval Agent", "agents/retrieval_agent.py",
     "Runs once per run: finds the most relevant 10-K paragraphs for growth and risks.",
     "ticker", "retrieved_context, retrieved_passages with sources (+ warning if filing missing)"),
    ("3. Fundamental Analyst (Parallel)", "agents/fundamental_analyst.py",
     "Runs concurrently in parallel with sentiment and risk analysts. Scores 9 valuation metrics.",
     "fundamentals (raw numbers)", "fundamental_metrics (name, value, verdict, meaning)"),
    ("4. Sentiment Analyst (Parallel)", "agents/sentiment_analyst.py",
     "Runs concurrently in parallel with fundamental and risk analysts. Gauges market mood.",
     "news, retrieved_context", "sentiment_analysis"),
    ("5. Risk Analyst (Parallel)", "agents/risk_analyst.py",
     "Runs concurrently in parallel with fundamental and sentiment analysts. Lists 10-K business risks.",
     "retrieved_context, sentiment_analysis", "risk_analysis"),
    ("6. Report Writer (Fan-In Join)", "agents/report_writer.py",
     "Waits for all 3 parallel analysts to complete. Writes cited JSON evidence summary and extracts key figures.",
     "everything above + critic_issues", "final_report, sources, numbers_check; revision_count + 1"),
    ("7. Critic Agent", "agents/critic_agent.py",
     "Scores the draft 0-10 with an APPROVED/REVISE verdict. Enforces numbers check. Max 2 revisions.",
     "final_report, numbers_check", "critic_json, critic_review, critic_issues"),
]

GLOSSARY = [
    ("Fan-Out / Fan-In", "A LangGraph parallel execution pattern where one node splits into multiple concurrent child nodes (fan-out), and a downstream node waits for all branches to complete (fan-in join)."),
    ("10-K", "The long annual report every big US company files with the SEC. Items 1A (Risk Factors) and 7 (MD&A) are the parts this app reads."),
    ("P/E (price/earnings)", "Share price divided by yearly profit per share. 15 means you pay $15 for each $1 of yearly profit. Lower is usually cheaper."),
    ("Forward P/E", "Same idea but using forecast profit instead of last year's. Shows what you pay for expected growth."),
    ("PEG ratio", "P/E divided by growth rate. Below ~1 can mean the price is cheap relative to how fast the company grows."),
    ("Price/book", "Share price versus the accounting value of the company's net assets. High values mean you pay mostly for future hopes."),
    ("Profit margin", "Share of each sales dollar kept as profit. 0.63 means 63 cents kept per dollar sold."),
    ("Debt/equity", "Company debt versus shareholder money. Lower is safer; high debt hurts when rates rise."),
    ("Free cash flow", "Cash left after paying for buildings and equipment. Positive cash funds dividends and buybacks."),
    ("52-week position", "Where today's price sits between its lowest (0) and highest (1) point of the last year."),
    ("Embeddings", "A chunk of text turned into a list of numbers capturing its meaning, so 'chip demand falls' and 'semiconductor slump' look similar to the computer."),
    ("Chunking", "Cutting a 200-page filing into small overlapping pieces so each piece fits into a search and a prompt."),
    ("Dense search", "Finding chunks by meaning (comparing embeddings) rather than exact words."),
    ("BM25", "Classic keyword search: chunks sharing rare query words score higher. Catches exact terms dense search may miss."),
    ("Reranking", "A second, slower model re-scores the shortlist so the best paragraphs end up on top."),
    ("LangGraph", "A library that runs agents as steps in a state graph: supporting parallel fan-out/fan-in branching and feedback cycles."),
    ("State", "The single shared record (ticker, news, metrics, report...) every agent reads and updates in turn."),
    ("Audit log", "A timestamped row in SQLite for every finished step: who acted, how long it took, in which run."),
    ("Critic loop", "The reviewer can send the report back once or twice with concrete issues; the writer must address them in the next pass."),
    ("Numbers check", "An anti-hallucination layer comparing extracted LLM metrics against raw yfinance source data with a 3% tolerance."),
]


def render_learn_page():
    """Draw the full learner page: diagram, agent cards, RAG explainer, numbers check, graph, limitations, glossary."""
    st.title("How it works")
    st.markdown("The app uses a LangGraph parallel graph topology: data preparation runs first, then three specialist analysts run concurrently in parallel, joining into a report writer and reviewer.")

    st.subheader("The LangGraph Parallel Flow (Fan-Out / Fan-In)")
    st.code(
        "                          ┌──▶ 3. Fundamentals ──┐\n"
        "                          │                      │\n"
        "1. Gather data ─▶ 2. Read 10-K ┼──▶ 4. Sentiment ────┼──▶ 6. Write report ─▶ 7. Critic ─▶ APPROVED ─▶ done\n"
        "                          │                      │            ▲\n"
        "                          └──▶ 5. Risks ─────────┘            │ REVISE (max 2×)\n"
        "                                                              └────────────────┘",
        language=None,
    )
    st.markdown("Nodes 1–2 prepare market & filing evidence. Nodes 3–5 execute **simultaneously in parallel** (fan-out). Node 6 waits for all 3 parallel branches to complete (fan-in join) before drafting the report. Node 7 reviews quality and can trigger a revision loop (max 2x).")

    st.subheader("Each agent: reads and writes")
    for title, code_file, does, reads, writes in AGENT_CARDS:
        with st.expander(title):
            st.markdown(f"**File:** `{code_file}`")
            st.markdown(f"**Does:** {does}")
            st.markdown(f"**Reads from shared state:** {reads}")
            st.markdown(f"**Writes to shared state:** {writes}")

    st.subheader("Anti-Hallucination Numbers Check")
    st.markdown(
        "To prevent LLM financial hallucinations:\n\n"
        "1. **Extraction:** The report writer extracts a list of `{label, value, data_key}` pairs for figures cited in prose.\n"
        "2. **Comparison (`verify_figures`):** Python compares each figure against raw yfinance inputs allowing a 3% relative tolerance for rounding.\n"
        "3. **Feedback:** If a mismatch is detected, the Critic Agent forces a `REVISE` verdict and feeds the correction to the writer.\n"
        "4. **Grading:** The numbers check result directly influences the calculated `evidence_strength`."
    )

    st.subheader("Live Interactive Parallel Graph Visualization")
    st.markdown(
        "The web app streams execution updates live using `app.stream(..., stream_mode='updates')`:\n\n"
        "- **Parallel SVG layout:** Renders parallel analyst branches splitting after `retrieval_agent` and joining at `report_writer`.\n"
        "- **Live status:** Nodes update dynamically (`Waiting`, `Running`, `Done`, `Warning`).\n"
        "- **Critic loop edge:** Highlights the `REVISE` feedback path with a counter (`REVISE (1x)`).\n"
        "- **Post-run inspector:** Users can select any agent node to inspect its role, file path, state inputs/outputs, duration, and output preview."
    )

    st.subheader("RAG in plain English")
    st.markdown(
        "RAG means: don't ask the LLM to remember the filing — hand it the right paragraphs.\n\n"
        "1. **Cut** the 10-K Risk + MD&A text into ~500-word overlapping chunks, each tagged "
        "with its source (e.g. `10-K NVDA, chunk 4`).\n"
        "2. **Meaning search:** turn every chunk and your question into embeddings and keep the "
        "closest matches (dense search).\n"
        "3. **Word search:** run BM25 keyword search in parallel — it catches exact terms like "
        "product names that meaning-search can miss.\n"
        "4. **Merge + dedupe:** combine both lists, drop duplicates, fuse the ranks.\n"
        "5. **Rerank (optional):** if you have a Cohere key, a specialist model re-orders the "
        "shortlist; without it, the fused order is kept.\n"
        "6. **Trim:** keep the best chunks up to ~4000 characters and paste them into the prompt, "
        "so every claim in the report can cite a numbered source."
    )

    st.subheader("Known Limitations (Stated Honestly)")
    st.warning(
        "- **AI summaries can be wrong:** LLM outputs are fluent but fallible; citations reduce but do not eliminate fabrication risk.\n"
        "- **Numbers check scope:** Verification checks extracted key numerical metrics against raw data; it cannot check un-extracted narrative context.\n"
        "- **Free data sources:** Market numbers come from free yfinance, RSS, and SEC EDGAR endpoints, which may experience delays or missing fields.\n"
        "- **Educational only:** Thresholds and leanings are teaching heuristics; this application is NOT investment advice."
    )

    st.subheader("Glossary")
    for term, meaning in GLOSSARY:
        st.markdown(f"**{term}** — {meaning}")
