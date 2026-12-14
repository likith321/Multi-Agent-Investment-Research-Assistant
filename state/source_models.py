"""Validate source payloads while keeping plain dictionaries in graph state."""
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from typing import Literal
from urllib.parse import urlparse

from pydantic import BaseModel, Field, FiniteFloat, field_validator, model_validator


def normalized_date(value):
    """Use UTC ISO timestamps; unknown publication dates remain empty."""
    if not value or isinstance(value, bool):
        return ""
    if isinstance(value, (int, float)):
        try:
            return datetime.fromtimestamp(value, timezone.utc).isoformat()
        except (ValueError, OverflowError, OSError):
            return ""
    try:
        moment = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except ValueError:
        try:
            moment = parsedate_to_datetime(str(value))
        except (ValueError, TypeError, OverflowError):
            return ""
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=timezone.utc)
    return moment.astimezone(timezone.utc).isoformat()


class NewsItem(BaseModel):
    title: str = Field(min_length=1)
    source: str = ""
    link: str = ""
    date: str = ""
    retrieved_via: Literal["google_rss", "yfinance", ""] = ""

    @field_validator("title", mode="before")
    @classmethod
    def clean_title(cls, value):
        return value.strip() if isinstance(value, str) else value

    @field_validator("link")
    @classmethod
    def valid_link(cls, value):
        if value:
            parsed = urlparse(value)
            if parsed.scheme not in {"http", "https"} or not parsed.netloc:
                raise ValueError("News link must be an HTTP or HTTPS URL")
        return value

    @field_validator("date", mode="before")
    @classmethod
    def clean_date(cls, value):
        return normalized_date(value)


class Fundamentals(BaseModel):
    stock_price: FiniteFloat | None = None
    trailing_pe: FiniteFloat | None = None
    forward_pe: FiniteFloat | None = None
    peg_ratio: FiniteFloat | None = None
    price_to_book: FiniteFloat | None = None
    profit_margin: FiniteFloat | None = None
    revenue_growth: FiniteFloat | None = None
    debt_to_equity: FiniteFloat | None = None
    free_cash_flow: FiniteFloat | None = None
    week_52_position: FiniteFloat | None = None
    analysis: str = ""


class FinancialTrend(BaseModel):
    series: str = Field(min_length=1)
    years: list[int]
    values: list[FiniteFloat | None]
    trend: Literal["growing", "flat", "declining", "not enough data"]
    unit: str

    @model_validator(mode="after")
    def matching_axis(self):
        if len(self.years) != len(self.values):
            raise ValueError("Each financial year must have one value")
        if self.years != sorted(set(self.years)):
            raise ValueError("Financial years must be unique and oldest first")
        return self


class FilingPassage(BaseModel):
    text: str = Field(min_length=1)
    source: str = Field(min_length=1)


class SourceStatus(BaseModel):
    source: str
    status: Literal["ok", "unavailable", "error"]
    fetched_at: str
    message: str = ""
