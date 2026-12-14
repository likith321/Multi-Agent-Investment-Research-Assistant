"""Grades evidence strength IN CODE (never by the LLM) from five documented signals.
Returns the strength plus the plain-word reasons behind it, e.g.
"Medium because: filing available, only 2 news items, critic 7/10".
"""
from datetime import datetime, timezone

FRESH_DAYS = 30  # news counts as fresh when the newest dated item is this recent
HIGH_CUTOFF = 4  # High needs all four live signals (numbers check still pending in Phase 4)
MEDIUM_CUTOFF = 2  # 2-3 positive signals read as Medium, 0-1 as Low


def _parse_date(raw: str):
    """Parse an RSS/yfinance date string, or None when it is missing or odd."""
    if not raw:
        return None
    from state.source_models import normalized_date

    stamp = normalized_date(raw)
    return datetime.fromisoformat(stamp) if stamp else None


def newest_news_date(news_items):
    """Return the newest parseable news date, or None when no date parses."""
    dates = [_parse_date(item.get("date")) for item in news_items]
    dates = [d for d in dates if d is not None]
    return max(dates) if dates else None


def describe_news_dates(news_items):
    """Describe the news date range for the UI, e.g. '8 items, Jan 3 - Jan 5, 2026'."""
    if not news_items:
        return "no news items"
    dates = [_parse_date(item.get("date")) for item in news_items]
    dates = [d for d in dates if d is not None]
    if not dates:
        return f"{len(news_items)} items, dates unavailable"
    start, end = min(dates), max(dates)
    span = start.strftime("%b %d") if start.date() != end.date() else end.strftime("%b %d, %Y")
    return f"{len(news_items)} items, {span} - {end.strftime('%b %d, %Y')}"


def grade_evidence(filing_available: bool, news_items, price_available: bool,
                   critic_score, numbers_check=None):
    """Grade evidence Low/Medium/High from five signals; numbers_check None means pending."""
    news_count = len(news_items or [])
    newest = newest_news_date(news_items or [])
    now = datetime.now(timezone.utc)
    fresh_news = newest is not None and (now - newest).days <= FRESH_DAYS

    positives = 0
    reasons = []

    if filing_available:
        positives += 1
        reasons.append("SEC filing available")
    else:
        reasons.append("no SEC filing available")

    if news_count >= 5:
        positives += 1
        reasons.append(f"{news_count} news items found")
    elif news_count > 0:
        reasons.append(f"only {news_count} news item{'s' if news_count > 1 else ''} found")
    else:
        reasons.append("no news items found")

    if price_available and fresh_news:
        positives += 1
        reasons.append("data from the last 30 days")
    elif not price_available:
        reasons.append("no live price")
    elif newest is None and news_count > 0:
        reasons.append("news dates unclear")
    else:
        reasons.append("newest news is older than 30 days")

    if critic_score is not None and critic_score >= 7:
        positives += 1
        reasons.append(f"critic {critic_score}/10")
    elif critic_score is not None:
        reasons.append(f"critic {critic_score}/10 (modest)")
    else:
        reasons.append("no critic score")

    if isinstance(numbers_check, dict):
        total = numbers_check.get("total", 0)
        mismatched = numbers_check.get("mismatched", 0)
        if mismatched == 0 and total > 0:
            positives += 1
            reasons.append(f"numbers check passed ({total} figures verified)")
        elif mismatched > 0:
            reasons.append(f"numbers check flagged {mismatched} mismatch(es)")
        else:
            reasons.append("numbers check pending")
    elif numbers_check is True:
        positives += 1
        reasons.append("numbers check passed")
    elif numbers_check is False:
        reasons.append("numbers check found mismatches")
    else:
        reasons.append("numbers check pending")

    if positives >= HIGH_CUTOFF:
        strength = "High"
    elif positives >= MEDIUM_CUTOFF:
        strength = "Medium"
    else:
        strength = "Low"
    return {"strength": strength, "reasons": reasons}
