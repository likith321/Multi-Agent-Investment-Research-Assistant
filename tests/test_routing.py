"""Tests the critic-to-report routing logic (no network needed)."""
from orchestration.routing import review_router
from state.research_state import ResearchState


def _state(verdict, revisions):
    """Build a minimal state with a parsed critic verdict."""
    return ResearchState(ticker="NVDA", critic_json={"score": 5, "issues": ["thin"], "verdict": verdict},
                         revision_count=revisions)


def test_revise_loops_back():
    """A REVISE verdict under the cap returns to the report writer."""
    assert review_router(_state("REVISE", 1)) == "report_writer"


def test_approved_ends():
    """An APPROVED verdict ends the run."""
    assert review_router(_state("APPROVED", 1)) == "end"


def test_revision_cap_ends_run():
    """Even a REVISE verdict ends the run once 2 revisions are done."""
    assert review_router(_state("REVISE", 2)) == "end"
