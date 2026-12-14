# Walkthrough: Learn This Project File By File

## The Project in 3 Sentences

Type a stock ticker and seven specialist AI agents research it using a LangGraph parallel graph topology: data preparation runs first, then three specialist analysts (fundamental, sentiment, risk) execute concurrently in parallel (fan-out/fan-in), joining into a report writer and critic reviewer. An anti-hallucination numbers check compares reported metrics against raw source data, and live streaming updates visualize the parallel LangGraph execution flow on an interactive SVG chart. Every step is logged to SQLite so you can replay what happened; missing data becomes a visible warning, never an invented guess.

## One NVDA Run, Step by Step

Each row is one hop: what runs, what goes in, what comes out.

| # | File | In | Out |
|---|------|----|-----|
| 0 | `main.py` (or `app.py` → `ui/runner.py`) | ticker `"NVDA"`, fresh `run_id` | final state printed / rendered |
| 1 | `orchestration/graph.py` | initial state | wires data prep → 3-way parallel fan-out → fan-in join → critic loop |
| 2 | `agents/data_gatherer.py` | ticker | `company_name`, `stock_price`, raw `fundamentals`, `news` (8 dicts) via `tools/finance_tools.py` + `tools/news_tools.py`, plus 5-year `financial_trends` |
| 3 | `agents/retrieval_agent.py` | ticker, run_id | `retrieved_context` + `retrieved_passages` (each tagged `10-K NVDA, chunk N`) via `retrieval/retrieval_pipeline.py` → `tools/filing_tools.py` → RAG pipeline |
| 4a | `agents/fundamental_analyst.py` **(Parallel)** | raw `fundamentals` | `fundamental_metrics`: 9 rows of name/value/verdict/meaning scored by `SCORE_RULES` (runs concurrently with 4b & 4c) |
| 4b | `agents/sentiment_analyst.py` **(Parallel)** | `news` + `retrieved_context` | `sentiment_analysis` prose via `utils/llm.py` (runs concurrently with 4a & 4c) |
| 4c | `agents/risk_analyst.py` **(Parallel)** | filing context + sentiment | `risk_analysis` prose (runs concurrently with 4a & 4b) |
| 5 | `agents/report_writer.py` **(Fan-In Join)** | all evidence + `critic_issues` (on loop-back) | waits for 4a, 4b, 4c to complete; writes `final_report` JSON; runs `tools/numbers_check.py` (`verify_figures`); `revision_count + 1` |
| 6 | `agents/critic_agent.py` | `final_report`, `numbers_check` | validated `critic_json` (score 0-10, issues, APPROVED/REVISE); enforces numbers verification; passes `critic_issues` for next pass |
| 7 | `orchestration/routing.py` | parsed verdict + `revision_count` | `"report_writer"` (REVISE and < 2 revisions) or `"end"` |
| — | `persistence/audit_store.py` | each agent's name, message, run_id, duration | SQLite rows; `get_audit_trail(run_id)` replays one run |
| — | `ui/runner.py` & `ui/graph_view.py` | stream events | `app.stream(..., stream_mode="updates")` streams live execution to parallel SVG graph, rendering live status, step durations, and node inspection |

A typical NVDA run ends: an evidence summary leaning Positive/Mixed/Cautious with a
code-graded strength (e.g. High because: SEC filing available, 8 news items, data from last 30 days, critic 8/10, numbers check passed),
verified numbers check metrics, 9 sources (1 filing chunk + 8 news links), and 7–9 audit rows.

## Why This Design?

- **LangGraph Parallel Fan-Out/Fan-In.** Spawns 3 analyst nodes concurrently after retrieval, cutting total pipeline execution time.
- **State Merging with Reducers.** Uses `Annotated[List[str], operator.add]` for log and warning lists so parallel nodes merge updates without conflicts.
- **Anti-hallucination numbers check (`tools/numbers_check.py`).** Compares LLM-extracted key figures against raw yfinance source data with a 3% tolerance. Mismatches trigger a critic `REVISE` loop.
- **Live streaming visualizer (`app.stream`).** Streams node completion updates live to an interactive SVG graph in Streamlit, highlighting execution statuses, parallel branches, per-node durations, and the critic's `REVISE` loop edge.
- **Hybrid search + optional reranking.** Dense search finds meaning, BM25 catches exact terms; merging both misses less than either alone.
- **Critic loop capped at 2.** A reviewer that can send work back improves drafts, and the cap guarantees the run always terminates.

## File Map

- `main.py` — CLI entry: takes a ticker (default NVDA), runs the graph, prints report + warnings + audit.
- `app.py` — Streamlit app: sidebar, live streaming parallel graph, 7 report tabs, History, How-it-works pages.
- `state/research_state.py` — shared notebook: `ResearchState` with `Annotated` reducers plus `ReportOutput` / `CriticOutput` / `KeyFigureOutput` shapes.
- `orchestration/graph.py` — LangGraph wiring with 3-way parallel fan-out and fan-in join.
- `orchestration/routing.py` — reads the parsed verdict, max 2 revisions, returns `report_writer` or `end`.
- `persistence/audit_store.py` — SQLite audit rows, `get_audit_trail(run_id)`, and saved-reports table.
- `agents/data_gatherer.py` — fetches price, fundamentals, news and 5-year trends.
- `agents/retrieval_agent.py` — single per-run filing retrieval; stores text + sourced passages.
- `agents/fundamental_analyst.py` — runs in parallel; scores raw numbers into good/neutral/weak metric rows.
- `agents/sentiment_analyst.py` — runs in parallel; mood from headlines + filing context.
- `agents/risk_analyst.py` — runs in parallel; top risks grounded in filing passages.
- `agents/report_writer.py` — fan-in join node; writes evidence summary with leaning, verdict-card fields, key figures, and scenarios; runs numbers check.
- `agents/critic_agent.py` — strict JSON score/issues/verdict; enforces numbers verification.
- `constants.py` — single home of full disclaimer and banner text.
- `tools/evidence_strength.py` — grades evidence Low/Medium/High in code.
- `tools/numbers_check.py` — verifies reported key figures against raw source inputs with rounding tolerance.
- `tools/news_tools.py` — ~8 real headlines: Google News RSS first, yfinance fallback.
- `tools/finance_tools.py` — yfinance numbers + `SCORE_RULES` thresholds + 5-year trends with code-computed labels.
- `tools/price_tools.py` — daily closes, MA50/MA200 and plain-words trend sentence.
- `tools/filing_tools.py` — downloads/caches latest 10-K, extracts Risk Factors + MD&A.
- `retrieval/` — chunking, embeddings, vector store, hybrid search, rerank, trim, pipeline.
- `ui/graph_view.py` — SVG parallel node graph generator (Fan-Out / Fan-In visualization).
- `ui/runner.py` — streaming pipeline runner (`stream_research_events`) and Graphviz DOT graph builder.
- `ui/node_info.py` — central registry of agent node metadata, titles, roles, reads, and writes.
- `ui/views.py` — tab renderers plus Markdown/PDF builders.
- `ui/learn.py` — content for the in-app How-it-works page.
- `tests/` — 33 unit tests for scoring, routing, JSON parsing, retrieval, numbers check, parallel graph visualizer.
