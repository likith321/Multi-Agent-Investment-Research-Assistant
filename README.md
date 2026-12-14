# Multi-Agent Investment Research Assistant

A Python and Streamlit application that researches a stock ticker using market
data, news, and SEC 10-K filings. LangGraph coordinates seven agents to produce
a cited report with an evidence-strength rating and numerical checks.

## Run the application

From PowerShell:

```powershell
cd "C:\Users\91849\Downloads\investment-research-main"
python -m streamlit run app.py
```

Open http://localhost:8501. Enter a ticker such as NVDA, AAPL, or MSFT and
click **Run research**. The application also supports saved history, Markdown
and PDF downloads, and a live graph with an agent inspector.

For a terminal-only report:

```powershell
python main.py NVDA
```

## Setup

Install dependencies if needed:

```powershell
python -m pip install -r requirements.txt
```

The existing `.env` file contains local configuration. Keep its credentials
private. For a new installation, create `.env` and set the relevant variables:

| Variable | Purpose |
| --- | --- |
| `GROQ_API_KEY` | Groq API key when using Groq |
| `GROQ_MODEL` | Optional Groq model override |
| `GEMINI_API_KEY` or `GOOGLE_API_KEY` | Gemini API key when using Gemini |
| `GEMINI_MODEL` | Optional first-choice Gemini model |
| `OPENAI_API_KEY` | OpenAI API key when using OpenAI |
| `OPENAI_MODEL` | Optional OpenAI model override |
| `COHERE_API_KEY` | Optional filing-passage reranking |
| `SEC_USER_AGENT` | Name and email for SEC filings, such as `Jane Doe jane@example.com` |

At least one LLM API key is needed. Provider selection in `utils/llm.py`
checks Groq first, then Gemini, then OpenAI. Leave the unused key blank.
The two primary key lines are `GROQ_API_KEY=` and `GEMINI_API_KEY=`.
When both are filled, Groq takes priority. The default Groq model is
`openai/gpt-oss-120b`. Provider selection is automatic and has no UI control. The optional Gemini SDK and OpenAI
package are needed only when using those integrations; the installed environment
must provide them for the corresponding SDK calls.

## Folder guide

| File or folder | Responsibility |
| --- | --- |
| `app.py` | Streamlit entry point and report pages |
| `main.py` | Command-line entry point |
| `constants.py` | Shared application text and disclaimers |
| `agents/` | Seven research agents |
| `orchestration/` | LangGraph connections and review routing |
| `state/` | Shared state, source-data validation models, reducers, and report schemas |
| `tools/` | Market data, news, filings, scoring, and numerical checks |
| `retrieval/` | Filing chunking, embeddings, hybrid search, and reranking |
| `utils/` | LLM provider calls and retries |
| `persistence/` | SQLite audit trail and saved reports |
| `ui/` | Charts, live graph, streaming runner, exports, and explanations |
| `tests/` | Offline automated checks |
| `docs/` | Walkthrough, interview notes, technical documentation, and review document |
| `sec_filings/` | Downloaded SEC filings reused by subsequent runs |
| `audit.db` | Existing research history and per-agent audit timings |
| `requirements.txt` | Python dependencies |

## Research workflow

1. **Data Gatherer** fetches prices, fundamentals, financial trends, and news.
2. **Retrieval Agent** retrieves relevant passages from a cached or downloaded 10-K.
3. **Fundamental, Sentiment, and Risk Analysts** run in parallel. Fundamentals
   uses local scoring rules; sentiment and risk analysis call an LLM.
4. **Report Writer** combines the evidence into a cited JSON report and checks
   extracted numbers against the source data.
5. **Critic Agent** reviews the report. The router either finishes or sends
   feedback to the writer, with at most two report-writing passes.

Source data is validated with the Pydantic models in `state/source_models.py`
before entering the shared state. Agents and the UI continue to receive plain
dictionaries. News uses an explicit HTTP timeout, normalized dates, duplicate
filtering, and the existing RSS-first/Yahoo-fallback order. Unavailable market
data is distinguished from a proven invalid ticker. SEC cache refreshes are
checked after 24 hours; cached evidence is retained if refresh fails. The SEC
filing date and local download timestamp are stored separately.

Each agent records its own execution duration in SQLite. The live graph displays
those durations; a very fast local calculation can round to `0.0s`.

## Verify the code

```powershell
python -B -m pytest tests/ -q -p no:cacheprovider
```

The tests run offline. A live research run additionally depends on working API
credentials, network access, and data-provider availability.

## Code walkthrough for the review

Start with `app.py`, then show `orchestration/graph.py` and
`state/research_state.py`. Explain the seven files in `agents/`, followed by
`retrieval/retrieval_pipeline.py`, `tools/numbers_check.py`, and
`persistence/audit_store.py`.

Supporting documents:

- [File-by-file walkthrough](docs/WALKTHROUGH.md)
- [Interview notes](docs/INTERVIEW_NOTES.md)
- [Technical documentation](docs/TECHNICAL_DOCUMENTATION.md)
- The project diary is in `docs/review/`.

This application provides educational evidence summaries. AI-generated reports
can contain errors, and free data sources may be delayed or rate limited.
