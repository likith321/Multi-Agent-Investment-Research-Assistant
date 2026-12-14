"""Metadata and plain-English descriptions for each node in the LangGraph pipeline.
Used by the UI graph inspector to explain what each agent reads, writes, and does.
"""

NODE_INFO = {
    "data_gatherer": {
        "title": "1. Data Gatherer",
        "file": "agents/data_gatherer.py",
        "role": "Fetches market price, key valuation ratios from yfinance, multi-year financial trends, and recent news headlines.",
        "reads": ["ticker"],
        "writes": ["company_name", "stock_price", "fundamentals", "news", "financial_trends"],
        "get_preview": lambda res: f"Company: {res.get('company_name', 'N/A')}, Price: ${res.get('stock_price', 'N/A')}, News count: {len(res.get('news', []))}",
    },
    "retrieval_agent": {
        "title": "2. Read 10-K (RAG)",
        "file": "agents/retrieval_agent.py",
        "role": "Reads SEC 10-K filing to extract Risk Factors and MD&A sections using vector chunk retrieval.",
        "reads": ["ticker"],
        "writes": ["retrieved_context", "retrieved_passages", "filing_date"],
        "get_preview": lambda res: f"Extracted {len(res.get('retrieved_passages', []))} 10-K passages (Filing date: {res.get('filing_date', 'N/A') or 'Local 10-K'})",
    },
    "fundamental_analyst": {
        "title": "3. Fundamental Analyst",
        "file": "agents/fundamental_analyst.py",
        "role": "Scores valuation metrics (P/E, Debt/Equity, ROE, Margins) as Good, Neutral, or Weak using transparent rule thresholds.",
        "reads": ["fundamentals"],
        "writes": ["fundamental_metrics", "fundamentals['analysis']"],
        "get_preview": lambda res: f"Scored {len(res.get('fundamental_metrics', []))} metrics. Tally: {res.get('fundamentals', {}).get('analysis', 'Done')}",
    },
    "sentiment_analyst": {
        "title": "4. Sentiment Analyst",
        "file": "agents/sentiment_analyst.py",
        "role": "Evaluates overall market mood and executive tone from news headlines and SEC filing context.",
        "reads": ["news", "retrieved_context"],
        "writes": ["sentiment_analysis"],
        "get_preview": lambda res: (res.get("sentiment_analysis") or "No sentiment text")[:150] + "...",
    },
    "risk_analyst": {
        "title": "5. Risk Analyst",
        "file": "agents/risk_analyst.py",
        "role": "Identifies key business, market, and operational risks grounded strictly in 10-K filing evidence.",
        "reads": ["retrieved_context", "sentiment_analysis"],
        "writes": ["risk_analysis"],
        "get_preview": lambda res: (res.get("risk_analysis") or "No risk text")[:150] + "...",
    },
    "report_writer": {
        "title": "6. Report Writer",
        "file": "agents/report_writer.py",
        "role": "Synthesizes gathered evidence into a structured JSON report with Bull/Base/Bear scenarios and key numerical figures.",
        "reads": ["all gathered evidence", "critic_issues"],
        "writes": ["final_report", "sources", "numbers_check"],
        "get_preview": lambda res: f"Research Leaning: {res.get('report', {}).get('research_leaning', 'N/A')}, Scenarios: {len(res.get('report', {}).get('scenarios', []))}",
    },
    "critic_agent": {
        "title": "7. Critic Agent",
        "file": "agents/critic_agent.py",
        "role": "Evaluates draft report quality (0-10), checks evidence grounding, and issues APPROVED or REVISE verdict.",
        "reads": ["final_report", "numbers_check"],
        "writes": ["critic_json", "critic_review", "critic_issues"],
        "get_preview": lambda res: f"Score: {res.get('critic', {}).get('score', 'N/A')}/10, Verdict: {res.get('critic', {}).get('verdict', 'N/A')}, Issues: {len(res.get('critic', {}).get('issues', []))}",
    },
}

