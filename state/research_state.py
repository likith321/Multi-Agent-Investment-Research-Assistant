"""Shared research state for the pipeline.
One ticker record that every agent reads and updates, plus the
validated shapes for the final report and the critic review.
"""
import operator
from typing import Annotated, Dict, List, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, FiniteFloat, field_validator

from constants import FULL_DISCLAIMER
from state.source_models import FinancialTrend, FilingPassage, Fundamentals, NewsItem, SourceStatus


class ScenarioOutput(BaseModel):
    """One Bull/Base/Bear scenario: narrative plus what would need to happen (no targets)."""

    name: str = "Scenario"
    narrative: str = ""
    what_would_need: str = ""  # concrete conditions, optional default to prevent validation crashes
    evidence: str = ""  # short cited support, optional default to prevent validation crashes


class KeyFigureOutput(BaseModel):
    """One numerical figure cited in the report mapped back to a source data field."""

    label: str = ""
    value: Optional[float] = None
    data_key: str = ""


class ReportOutput(BaseModel):
    """Validated shape of the final evidence summary (a leaning, never advice)."""

    summary: str
    bullish: List[str]
    bearish: List[str]
    # What the evidence as a whole suggests. The LLM writes this; strength is graded in code.
    research_leaning: Literal["Positive", "Mixed", "Cautious"]
    # Verdict-card fields: top evidence, the main risk, and what could change the view.
    top_reasons: List[str] = []  # exactly 3, each carrying its citation like [1]
    biggest_risk: str = ""  # the single most important risk, one line
    watch_items: List[str] = []  # 2-3 concrete things to watch, from the evidence only
    scenarios: List[ScenarioOutput] = []  # Bull, Base, Bear — narratives, never price targets
    key_figures: List[KeyFigureOutput] = []  # extracted figures mapped to source data keys
    # Boilerplate the pipeline guarantees: sources/reasons/strength/disclaimer are
    # attached by code, so the model may leave them empty.
    sources: List[str] = []
    evidence_strength: str = ""
    strength_reasons: List[str] = []
    disclaimer: str = FULL_DISCLAIMER


class CriticOutput(BaseModel):
    """Validated shape of the critic review."""

    score: int = Field(ge=0, le=10)
    issues: List[str]
    verdict: Literal["APPROVED", "REVISE"]


def take_last(left, right):
    """Reducer for parallel graph steps: keep new non-empty values over empty/None ones."""
    if right is None:
        return left
    if isinstance(right, (str, list, dict)) and not right and left:
        return left
    return right


def add_unique_warnings(left: List[str], right: List[str]) -> List[str]:
    """Reducer for state.warnings: combines list items while preserving order and uniqueness."""
    combined = (left or []) + (right or [])
    return list(dict.fromkeys(combined))


class ResearchState(BaseModel):
    """The single record passed from agent to agent through the graph."""

    model_config = ConfigDict(validate_assignment=True)

    ticker: Annotated[str, take_last]
    run_id: Annotated[str, take_last] = ""

    company_name: Annotated[Optional[str], take_last] = None
    stock_price: Annotated[Optional[FiniteFloat], take_last] = None

    # Each news item: {title, source, link, date}. Empty means source failed.
    news: Annotated[List[Dict], take_last] = []

    # Validated raw numbers from yfinance (stock_price, trailing_pe, ...).
    fundamentals: Annotated[Dict, take_last] = {}
    # Scored metrics, each {name, value, verdict, meaning}.
    fundamental_metrics: Annotated[List[Dict], take_last] = []

    # Multi-year financial trends, each {series, years, values, trend, unit}.
    financial_trends: Annotated[List[Dict], take_last] = []

    sentiment_analysis: Annotated[Optional[str], take_last] = None
    risk_analysis: Annotated[Optional[str], take_last] = None

    # Filing evidence. Passages keep their source so the report can cite them.
    retrieved_context: Annotated[str, take_last] = ""
    retrieved_passages: Annotated[List[Dict], take_last] = []  # each {text, source}
    filing_date: Annotated[str, take_last] = ""  # actual SEC filing date, empty when unknown
    filing_downloaded_at: Annotated[str, take_last] = ""
    source_statuses: Annotated[Dict, take_last] = {}

    # When this run fetched its market data (ISO timestamp); shown as "Data as of".
    data_as_of: Annotated[str, take_last] = ""

    citations: Annotated[List[str], take_last] = []
    sources: Annotated[List[str], take_last] = []

    # Validated report JSON (see ReportOutput). Empty dict means it failed.
    final_report: Annotated[Dict, take_last] = {}

    # Evidence strength graded in code after the run (see tools/evidence_strength.py).
    evidence_strength: Annotated[str, take_last] = ""
    strength_reasons: Annotated[List[str], take_last] = []

    # Anti-hallucination verification results for reported numbers.
    numbers_check: Annotated[Dict, take_last] = {}

    critic_review: Annotated[Optional[str], take_last] = None
    critic_json: Annotated[Dict, take_last] = {}
    critic_issues: Annotated[List[str], take_last] = []
    revision_count: Annotated[int, take_last] = 0

    # Visible warnings shown in the UI. Never fake data, warn instead.
    warnings: Annotated[List[str], add_unique_warnings] = []

    audit_log: Annotated[List[str], operator.add] = []

    # Validate nested payloads at creation and assignment, then retain dictionaries
    # so existing agents, UI, persistence, and reducers keep the same interface.
    @field_validator("news", mode="before")
    @classmethod
    def validate_news(cls, value):
        return [NewsItem.model_validate(item).model_dump(exclude_unset=True) for item in value]

    @field_validator("fundamentals", mode="before")
    @classmethod
    def validate_fundamentals(cls, value):
        return Fundamentals.model_validate(value).model_dump(exclude_unset=True)

    @field_validator("financial_trends", mode="before")
    @classmethod
    def validate_trends(cls, value):
        return [FinancialTrend.model_validate(item).model_dump() for item in value]

    @field_validator("retrieved_passages", mode="before")
    @classmethod
    def validate_passages(cls, value):
        return [FilingPassage.model_validate(item).model_dump() for item in value]

    @field_validator("source_statuses", mode="before")
    @classmethod
    def validate_statuses(cls, value):
        return {name: SourceStatus.model_validate(item).model_dump() for name, item in value.items()}
