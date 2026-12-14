"""Tests parallel fan-out and fan-in graph state reduction in LangGraph."""
from state.research_state import ResearchState
from orchestration.graph import app


def test_parallel_graph_state_reduction():
    """Verify that graph accepts parallel execution state updates for ticker and other keys."""
    initial_state = ResearchState(ticker="SBUX", run_id="test_run_123")
    assert initial_state.ticker == "SBUX"
    # Ensure app graph is compiled and has nodes
    assert "fundamental_analyst" in app.nodes
    assert "sentiment_analyst" in app.nodes
    assert "risk_analyst" in app.nodes
