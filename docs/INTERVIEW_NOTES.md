# Interview Notes: Explain This Project With Confidence

## 30-Second Pitch

"I built a multi-agent investment research assistant powered by LangGraph: you type a stock ticker and seven
specialist agents research it — fetching prices, news, and the company's 10-K filing, running fundamental,
sentiment, and risk analysts concurrently in parallel (fan-out/fan-in), then writing and reviewing a cited evidence summary.
Everything is traced in an SQLite database, evidence strength is graded in code (not by the AI), an anti-hallucination
numbers check verifies reported figures against raw inputs, and a live parallel graph visualizer lets you inspect every node."

## 2-Minute Explanation

"The pipeline runs on a LangGraph parallel state graph with one shared Pydantic state object — a notebook every
agent reads and updates. First the data gatherer pulls live prices, headlines, and 5-year trends, then a
retrieval agent searches the latest 10-K filing using hybrid RAG (dense vector + BM25 keyword search).
At this point, the graph fans out to run three specialist analysts concurrently in parallel: fundamental analyst,
sentiment analyst, and risk analyst. Once all three finish, the graph fans in to the report writer, which produces
validated JSON with numbered citations and key figures. A Python `verify_figures` module checks reported numbers against
raw inputs. A critic agent enforces numbers verification and review quality (max 2 revisions). The entire pipeline streams live node execution to an interactive SVG/Graphviz parallel visualizer."

## 5-Minute Architecture Walkthrough

1. **Entry:** `main.py` (CLI) or `app.py` (Streamlit) creates a `run_id` and invokes the LangGraph app with `{ticker, run_id}`.
2. **State & Reducers:** `ResearchState` carries ticker, news, fundamentals, scored metrics, trends, filing context, sentiment, risk, report JSON, key figures, numbers check, critic JSON, and warnings/audit logs. List fields use `Annotated[List[str], operator.add]` reducers so parallel branches merge cleanly.
3. **Graph Topology (`orchestration/graph.py`):**
   - Sequential start: `data_gatherer` → `retrieval_agent`.
   - **Parallel Fan-Out**: `retrieval_agent` branches concurrently into `fundamental_analyst`, `sentiment_analyst`, and `risk_analyst`.
   - **Parallel Fan-In**: `fundamental_analyst`, `sentiment_analyst`, and `risk_analyst` join into `report_writer`.
   - Reviewer Loop: `report_writer` → `critic_agent` → `review_router` (REVISE loops back to `report_writer`, max 2x).
4. **Data & RAG:** `tools/` hits Google RSS/yfinance/SEC EDGAR. `retrieval/` chunks 10-K, embeds with bge-small, stores in fresh Chroma collection, fuses dense + BM25 ranks, optionally reranks with Cohere, and trims budget.
5. **Anti-Hallucination (`tools/numbers_check.py`):** `verify_figures` compares LLM-reported metrics against raw yfinance inputs with 3% relative tolerance. Mismatches trigger a critic REVISE loop.
6. **Observability & Visualizer:** `persistence/audit_store.py` logs every agent; `app.stream(..., stream_mode="updates")` streams live execution to an interactive SVG parallel graph (`ui/graph_view.py`), rendering status badges, step durations, progress percentage, and node inspection.

## 6 Deep-Dive Conceptual Design Questions (Interview Essentials)

### 1. Why LangGraph parallel fan-out/fan-in over a linear chain or plain LangChain?
In a linear chain, nodes execute one after another even when they have no data dependency on each other. In our research pipeline, after `retrieval_agent` fetches the 10-K filing, `fundamental_analyst`, `sentiment_analyst`, and `risk_analyst` only read independent parts of the shared state. LangGraph fan-out allows us to run all three analysts concurrently in parallel threads, reducing total pipeline latency. The downstream `report_writer` acts as a fan-in join node that automatically waits for all three parallel branches to complete.

### 2. How do parallel nodes avoid state conflicts in LangGraph?
Each parallel analyst writes to its own isolated state keys (`fundamental_metrics`, `sentiment_analysis`, `risk_analysis`). Shared metadata fields like `warnings` and `audit_log` use LangGraph reducers (`Annotated[List[str], operator.add]`). When parallel nodes return their updates, LangGraph automatically concatenates the lists without race conditions or overwrites.

### 3. Why did `evidence_strength` replace a 0–100 "confidence" number?
LLMs generate 0–100% "confidence" scores out of thin air — they are uncalibrated, hallucinated numbers. In contrast, `evidence_strength` (Low | Medium | High) is programmatically computed in Python code (`tools/evidence_strength.py`) from 5 verifiable, documented signals:
- Is the 10-K filing available?
- Are there 5+ news items?
- Is the data fresh (within 30 days)?
- Is the critic review score >= 7/10?
- Did the anti-hallucination numbers check pass with zero mismatches?

### 4. Why did labels change from Buy/Hold/Sell to a research leaning (Positive / Mixed / Cautious)?
An AI research tool must never issue financial advice, commands ("you should buy"), or recommendations. Financial decisions depend on individual investor risk tolerance, tax situation, and portfolio composition. A research leaning (Positive, Mixed, or Cautious) describes what the collected evidence points toward without instructing the reader what to do with their money.

### 5. How does the numbers check reduce hallucination, and what can it NOT catch?
- **How it reduces hallucination:** The report writer extracts a list of key numerical figures (`key_figures`: `{label, value, data_key}`). A pure Python function (`verify_figures`) compares reported values against raw source data from yfinance (e.g., comparing reported P/E of 25.4 against actual 25.4). Mismatches trigger an automatic `REVISE` loop from the Critic Agent.
- **What it cannot catch:** The numbers check verifies extracted numerical key figures against raw dataset keys. It cannot verify qualitative prose claims or un-extracted numbers in free-text paragraphs.

### 6. Why do Bull / Base / Bear scenarios avoid price targets?
Scenario analysis explores three narrative futures based on cited evidence and explicit conditions ("what would need to happen"). Fabricating exact numerical price targets (e.g. "$150 in 12 months") or probability percentages (e.g. "65% chance") creates a false sense of mathematical certainty that no LLM or simple model can justify.

## 15 Likely Technical Questions & Answers

1. **Why multiple agents instead of one big prompt?** Separation of concerns: each step has its own inputs, retry and warning logic, and audit trail.
2. **Why LangGraph instead of plain function calls?** LangGraph natively supports parallel fan-out/fan-in branching, critic loops, checkpointing, and real-time event streaming.
3. **Why Pydantic for state?** Typed fields catch shape errors at agent boundaries, and JSON schemas are enforced by validation.
4. **How do you handle hallucination?** Prompts restrict evidence; citations map to retrieved chunks/news links; `verify_figures` checks reported numbers against raw inputs; and missing sources produce visible warnings.
5. **What breaks most often?** LLM JSON compliance (mitigated by short prompts, temp 0, parse retries), Groq rate limits, and EDGAR throttling (handled via local disk caching).
6. **Why hybrid search, not just vectors?** Vectors find meaning but miss exact terms; BM25 catches keywords but misses paraphrasing. Fusing both misses less.
7. **Why is Cohere optional?** A paid key must never block the app. Without it, the fused dense+BM25 order is kept.
8. **Why a fresh Chroma collection per run?** Isolates runs and stops cross-ticker chunk leakage.
9. **How does the critic loop terminate?** `revision_count` increments in the report writer and the router ends the run at 2 revisions regardless of verdict.
10. **Why SQLite?** Zero-server, file-local, queryable per run — perfect for a demo with a History feature.
11. **How does parallel fan-out/fan-in improve performance?** Runs 3 LLM analyst calls concurrently instead of sequentially, cutting analysis latency significantly.
12. **How would you evaluate report quality?** Citation precision, faithfulness sampling, numbers-check pass rates, and critic-score distributions.
13. **Why temperature 0 for writer/critic but 0.3 elsewhere?** Structured outputs need determinism; prose analysis benefits from slight variety.
14. **What happens with a bad ticker or no API key?** Validation rejects malformed symbols; missing keys fail fast with friendly messages.
15. **Is this investment advice?** No — every report carries a prominent disclaimer. Thresholds are teaching heuristics and LLM prose can be fallible.

## Known Limitations — Stated Honestly

- **AI summaries can be wrong:** Outputs are LLM-generated prose; citations and numbers checks reduce but do not eliminate fabrication risk.
- **Numbers check scope:** The check covers extracted numerical key figures against raw dataset fields; it cannot verify un-extracted text claims or narrative context.
- **Data timeliness & coverage:** Market data comes from free public endpoints (yfinance, Google News RSS, SEC EDGAR), which may experience rate limits or delayed updates.
- **Teaching heuristics:** Financial scoring rules (`SCORE_RULES`) are simple teaching defaults, not professional valuation models.
- **Not investment advice:** This application is strictly an educational research tool.
