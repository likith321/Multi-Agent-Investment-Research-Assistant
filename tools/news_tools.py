"""Fetch up to eight validated headlines: Google RSS, then Yahoo fallback."""
import time
from urllib.parse import quote

import feedparser
import requests
import yfinance as yf
from pydantic import ValidationError

from state.source_models import NewsItem

NEWS_RSS_URL = "https://news.google.com/rss/search?q={ticker}%20stock&hl=en-US&gl=US&ceid=US:en"
MAX_HEADLINES = 8
REQUEST_TIMEOUT = 10


def _normalize_items(raw_items):
    """Drop malformed and duplicate stories without inventing missing dates."""
    items, seen_titles, seen_links = [], set(), set()
    for raw in raw_items:
        try:
            item = NewsItem.model_validate(raw).model_dump()
        except (ValidationError, TypeError):
            continue
        title = item["title"].casefold()
        link = item["link"]
        if title in seen_titles or (link and link in seen_links):
            continue
        seen_titles.add(title)
        if link:
            seen_links.add(link)
        items.append(item)
        if len(items) == MAX_HEADLINES:
            break
    return items


def _from_google_rss(ticker: str):
    """Apply an HTTP timeout before parsing the RSS response bytes."""
    response = requests.get(NEWS_RSS_URL.format(ticker=quote(ticker, safe="")),
                            timeout=REQUEST_TIMEOUT)
    response.raise_for_status()
    feed = feedparser.parse(response.content)
    raw_items = []
    for entry in feed.entries:
        source = entry.get("source") or {}
        raw_items.append({
            "title": entry.get("title", ""),
            "source": (source.get("title", "") if isinstance(source, dict) else "") or "Google News",
            "link": entry.get("link") or "",
            "date": entry.get("published") or "",
            "retrieved_via": "google_rss",
        })
    items = _normalize_items(raw_items)
    if not items:
        raise ValueError("Google News RSS returned no usable entries")
    return items


def _from_yfinance(ticker: str):
    """Handle both nested and legacy Yahoo stories, including null fields."""
    raw_items = []
    for story in yf.Ticker(ticker).news or []:
        if not isinstance(story, dict):
            continue
        content = story.get("content") or story
        if not isinstance(content, dict):
            continue
        provider = content.get("provider") or {}
        click = content.get("clickThroughUrl") or content.get("canonicalUrl") or {}
        raw_items.append({
            "title": content.get("title") or "",
            "source": (provider.get("displayName") if isinstance(provider, dict) else "")
                      or content.get("publisher") or "Yahoo Finance",
            "link": (click.get("url") if isinstance(click, dict) else "") or content.get("link") or "",
            "date": content.get("pubDate") or content.get("providerPublishTime") or "",
            "retrieved_via": "yfinance",
        })
    items = _normalize_items(raw_items)
    if not items:
        raise ValueError("yfinance returned no usable news")
    return items


def get_news(ticker: str):
    """Keep the existing RSS-first strategy with one retry and Yahoo fallback."""
    for attempt in (0, 1):
        try:
            return _from_google_rss(ticker)
        except Exception:
            if attempt == 0:
                time.sleep(1)
    try:
        return _from_yfinance(ticker)
    except Exception:
        return []
