"""All report rendering: tab contents, Markdown/PDF downloads.
Every function takes the plain result dict from ui.runner, so views stay testable.
"""
from constants import FULL_DISCLAIMER

LEANING_STYLE = {  # a summary of the evidence, never investment advice
    "Positive": ("", "Positive", "green"),
    "Mixed": ("", "Mixed", "orange"),
    "Cautious": ("", "Cautious", "red"),
}
STRENGTH_STYLE = {  # word + colour, clean professional UI
    "High": ("", "High", "green"),
    "Medium": ("", "Medium", "orange"),
    "Low": ("", "Low", "red"),
}
METRIC_STYLE = {  # label + colour, clean professional UI
    "good": ("", "Good", "green"),
    "neutral": ("", "Neutral", "gray"),
    "weak": ("", "Weak", "orange"),
    "no data": ("", "No data", "gray"),
}


def leaning_badge(research_leaning: str):
    """Return (icon, label, colour) for a Positive/Mixed/Cautious leaning badge."""
    return LEANING_STYLE.get(research_leaning, ("", research_leaning or "No leaning", "gray"))


def strength_line(result):
    """Return a one-line 'Medium because: ...' summary for the UI."""
    strength = result.get("evidence_strength", "")
    reasons = result.get("strength_reasons", [])
    return f"{strength} because: {', '.join(reasons)}" if reasons else strength


def data_as_of_line(result):
    """Return the per-source date line: price time, filing date, news range."""
    filing = result.get("filing_date") or ("date unknown" if result.get("retrieved_passages") else "filing unavailable")
    # Older saved runs used the local save date. Keep their original label.
    filing_label = "Filing date" if "filing_downloaded_at" in result else "Filing saved"
    return (f"Data as of {result.get('data_as_of') or 'unknown'} | "
            f"Price at fetch time | {filing_label} {filing} | News: {result.get('news_date_range', '')}")


def verdict_card_data(result):
    """Collect the 10-second card fields with safe fallbacks for a missing report."""
    report = result.get("report") or {}
    return {
        "top_reasons": (report.get("top_reasons") or [])[:3],
        "biggest_risk": report.get("biggest_risk") or "No single risk identified.",
        "watch_items": (report.get("watch_items") or [])[:3],
    }


def sentiment_tone(sentiment_text: str):
    """Guess a one-word tone chip from the sentiment prose (transparent keyword scan)."""
    text = (sentiment_text or "").lower()
    if any(word in text for word in ("positive", "bullish", "optimistic", "favourable", "favorable")):
        return "Positive"
    if any(word in text for word in ("negative", "bearish", "pessimistic", "gloomy")):
        return "Negative"
    return "Mixed"


def _format_value(value):
    """Format a metric value for display; missing data shows a dash, never a guess."""
    if value is None:
        return "—"
    if isinstance(value, float) and abs(value) > 1_000_000:
        return f"{value / 1e9:.1f}B"  # big cash figures read better in billions
    if isinstance(value, float):
        return f"{value:.2f}"
    return str(value)


def build_markdown(result):
    """Build the downloadable Markdown report from a result dict."""
    report = result.get("report") or {}
    warning_lines = [f"- {w}" for w in result.get("warnings", [])] or ["- none"]
    lines = [
        f"> {FULL_DISCLAIMER}",
        "",
        f"# {result.get('company_name')} ({result.get('ticker')})",
        f"Research leaning: {report.get('research_leaning')} | Evidence strength: {strength_line(result)}",
        f"Price: {result.get('stock_price')} | Run {result.get('run_id')}",
        data_as_of_line(result),
        "",
        "## Summary",
        report.get("summary", ""),
        "",
        "## Bullish",
        *[f"- {point}" for point in report.get("bullish", [])],
        "",
        "## Bearish",
        *[f"- {point}" for point in report.get("bearish", [])],
        "",
        "## Top reasons",
        *[f"- {reason}" for reason in (report.get("top_reasons") or [])],
        "",
        "## Biggest risk",
        report.get("biggest_risk", ""),
        "",
        "## What would change this view",
        *[f"- {item}" for item in (report.get("watch_items") or [])],
        "",
        "## Scenarios",
        *[f"### {s.get('name', '')}\n{s.get('narrative', '')}\n"
          f"Needs: {s.get('what_would_need', '')}\nEvidence: {s.get('evidence', '')}"
          for s in (report.get("scenarios") or [])],
        "",
        "## Fundamentals",
        *[f"- {m['name']}: {m['value']} ({m['verdict']}) - {m['meaning']}"
          for m in result.get("fundamental_metrics", [])],
        "",
        "## Sentiment",
        result.get("sentiment_analysis", ""),
        "",
        "## Risks",
        result.get("risk_analysis", ""),
        "",
        "## Sources",
        *[f"{i}. {source}" for i, source in enumerate(report.get("sources", []), 1)],
        "",
        "## Warnings",
        *warning_lines,
        "",
        f"*{FULL_DISCLAIMER}*",
    ]
    return "\n".join(lines)


def _ascii(text: str):
    """Strip non-Latin characters: PDF core fonts cannot render them."""
    replacements = {"–": "-", "—": "-", "’": "'", "“": '"', "”": '"', "•": "-", "…": "..."}
    for old, new in replacements.items():
        text = text.replace(old, new)
    return text.encode("latin-1", errors="replace").decode("latin-1")


def build_pdf_bytes(result):
    """Build a simple one-column PDF of the report (tiny fpdf2 dependency)."""
    from fpdf import FPDF

    report = result.get("report") or {}
    pdf = FPDF()
    pdf.set_auto_page_break(auto=True, margin=20)
    pdf.add_page()
    ew = pdf.epw  # effective page width (page width - left margin - right margin)
    pdf.set_font("Helvetica", "B", 18)
    pdf.cell(ew, 12, _ascii(f"{result.get('company_name')} ({result.get('ticker')})"), new_x="LMARGIN", new_y="NEXT")
    pdf.set_font("Helvetica", "", 11)
    pdf.cell(ew, 8, _ascii(f"Research leaning: {report.get('research_leaning')} | "
                           f"Evidence: {strength_line(result)} | Price: {result.get('stock_price')}"),
             new_x="LMARGIN", new_y="NEXT")
    pdf.set_font("Helvetica", "I", 8)
    # Disclaimer and date line: use effective width so wrapping works
    pdf.multi_cell(ew, 4, _ascii(FULL_DISCLAIMER))
    pdf.set_font("Helvetica", "I", 7)
    pdf.multi_cell(ew, 4, _ascii(data_as_of_line(result)))
    pdf.ln(4)
    for heading, body in (("Summary", report.get("summary", "")),
                          ("Top reasons", "\n".join(f"- {r}" for r in (report.get("top_reasons") or []))),
                          ("Biggest risk", report.get("biggest_risk", "")),
                          ("What would change this view",
                           "\n".join(f"- {w}" for w in (report.get("watch_items") or []))),
                          ("Bullish", "\n".join(f"- {p}" for p in report.get("bullish", []))),
                          ("Bearish", "\n".join(f"- {p}" for p in report.get("bearish", []))),
                          ("Disclaimer", FULL_DISCLAIMER)):
        pdf.set_font("Helvetica", "B", 13)
        pdf.cell(ew, 10, _ascii(heading), new_x="LMARGIN", new_y="NEXT")
        pdf.set_font("Helvetica", "", 11)
        pdf.multi_cell(ew, 6, _ascii(body or "-"))
        pdf.ln(2)
    return bytes(pdf.output())
