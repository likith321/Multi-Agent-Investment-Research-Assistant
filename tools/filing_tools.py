"""Downloads the latest 10-K filing and extracts Risk Factors + MD&A as plain text.
Uses sec-edgar-downloader with the SEC user agent from .env, and caches
filings on disk, checking for a newer filing after 24 hours. Cached evidence
remains usable if a refresh fails; missing evidence produces a warning.
"""
import glob
import os
import re
import time
from datetime import datetime, timezone
from pathlib import Path

from bs4 import BeautifulSoup
from dotenv import load_dotenv
from sec_edgar_downloader import Downloader

load_dotenv()

DOWNLOAD_DIR = "sec_filings"
MAX_CHARS_PER_SECTION = 12000
CACHE_REFRESH_SECONDS = 24 * 60 * 60
_last_refresh_checks = {}


def _sec_identity():
    """Split SEC_USER_AGENT ('Name email') into the (name, email) the SEC requires."""
    raw = os.getenv("SEC_USER_AGENT", "").strip().strip('"')
    parts = raw.split()
    if len(parts) < 2 or "@" not in parts[-1]:
        return None, None  # .env must look like: SEC_USER_AGENT="Jane Doe jane@example.com"
    return " ".join(parts[:-1]), parts[-1]


def _find_saved_filing(ticker: str):
    """Return the newest downloaded 10-K file, or None if nothing is cached."""
    pattern = str(Path(DOWNLOAD_DIR) / "sec-edgar-filings" / ticker.upper() / "10-K" / "*" / "*")
    candidates = [p for p in glob.glob(pattern) if p.endswith((".html", ".htm", ".txt"))]
    return max(candidates, key=lambda p: (_file_date(p), Path(p).parent.name, os.path.getmtime(p))) if candidates else None


def _file_date(path):
    """Read the actual SEC filed-as-of date from the submission header."""
    try:
        with open(path, encoding="utf-8", errors="ignore") as handle:
            header = handle.read(65536)
        match = re.search(r"FILED\s+AS\s+OF\s+DATE:\s*(\d{8})", header, flags=re.IGNORECASE)
        return datetime.strptime(match.group(1), "%Y%m%d").date().isoformat() if match else ""
    except (OSError, ValueError):
        return ""


def _downloaded_at(path):
    """Keep the local file timestamp separate from the SEC filing date."""
    try:
        return datetime.fromtimestamp(os.path.getmtime(path), timezone.utc).isoformat(timespec="seconds")
    except OSError:
        return ""


def _extract_section(plain_text: str, start_pat: str, end_pat: str):
    """Cut text between two ITEM headings; empty string when headings are not found."""
    match = re.search(start_pat + r"(.*?)" + end_pat, plain_text, flags=re.IGNORECASE | re.DOTALL)
    return match.group(1).strip() if match else ""


def fetch_filing_text(ticker: str):
    """Download (or reuse) the latest 10-K and return Risk Factors + MD&A text."""
    company, email = _sec_identity()
    if not company or not email:
        return {"text": "", "label": "", "filing_date": "",
                "warning": "SEC_USER_AGENT missing in .env, skipped 10-K download."}

    path = _find_saved_filing(ticker)
    refresh_warning = ""
    now = time.time()
    cache_key = (str(Path(DOWNLOAD_DIR).resolve()), ticker.upper())
    checked_at = max(os.path.getmtime(path), _last_refresh_checks.get(cache_key, 0)) if path else 0
    if path is None or now - checked_at >= CACHE_REFRESH_SECONDS:
        for attempt in (0, 1):
            try:
                Downloader(company, email, DOWNLOAD_DIR).get("10-K", ticker.upper(), limit=1)
                path = _find_saved_filing(ticker) or path
                _last_refresh_checks[cache_key] = now
                break
            except Exception:
                if attempt == 1:
                    if path is None:
                        return {"text": "", "label": "", "filing_date": "", "filing_downloaded_at": "",
                                "warning": f"Could not download 10-K for {ticker}."}
                    # Preserve cached evidence when SEC is temporarily unavailable.
                    refresh_warning = "Could not check for a newer 10-K; using the cached filing."
                    _last_refresh_checks[cache_key] = now
                else:
                    time.sleep(2)
    if path is None:
        return {"text": "", "label": "", "filing_date": "", "filing_downloaded_at": "",
                "warning": f"No 10-K found for {ticker}."}

    try:
        with open(path, encoding="utf-8", errors="ignore") as handle:
            soup = BeautifulSoup(handle.read(), "html.parser")
        # Flatten HTML to text first: headings survive as plain "ITEM 1A" lines.
        plain = re.sub(r"[ \t]+", " ", soup.get_text(separator="\n"))
        risks = _extract_section(plain, r"ITEM\s*1A.*?RISK FACTORS", r"ITEM\s*1B")
        mda = _extract_section(plain, r"ITEM\s*7\b.*?DISCUSSION", r"ITEM\s*7A")
        label = f"10-K {ticker.upper()} ({Path(path).parent.name})"
        combined = f"RISK FACTORS\n{risks[:MAX_CHARS_PER_SECTION]}\n\nMD&A\n{mda[:MAX_CHARS_PER_SECTION]}".strip()
        if not risks and not mda:  # headings vary by filer, fall back to the filing head
            return {"text": plain[:MAX_CHARS_PER_SECTION], "label": label,
                    "filing_date": _file_date(path), "filing_downloaded_at": _downloaded_at(path),
                    "warning": " ".join(filter(None, [refresh_warning, "10-K sections not located; using filing head as context."]))}
        return {"text": combined, "label": label, "filing_date": _file_date(path), "filing_downloaded_at": _downloaded_at(path),
                "warning": refresh_warning}
    except Exception:
        return {"text": "", "label": "", "filing_date": "", "warning": f"Could not parse 10-K for {ticker}."}
