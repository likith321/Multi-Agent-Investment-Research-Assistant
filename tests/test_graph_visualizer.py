"""Unit tests for LangGraph graph DOT rendering and node metadata inspectability.
"""
from ui.node_info import NODE_INFO
from ui.runner import build_graph_dot


def test_node_info_completeness():
    """Verify all 7 agents have plain-English titles, roles, reads, and writes."""
    expected_nodes = [
        "data_gatherer",
        "retrieval_agent",
        "fundamental_analyst",
        "sentiment_analyst",
        "risk_analyst",
        "report_writer",
        "critic_agent",
    ]
    for node_id in expected_nodes:
        assert node_id in NODE_INFO
        info = NODE_INFO[node_id]
        assert "title" in info
        assert "file" in info
        assert "role" in info
        assert isinstance(info["reads"], list)
        assert isinstance(info["writes"], list)


def test_build_graph_dot_rendering():
    """Verify build_graph_dot outputs valid DOT format with status badges and revision highlights."""
    sample_states = {
        "data_gatherer": {"status": "done", "duration_s": 0.5},
        "retrieval_agent": {"status": "warning", "duration_s": 1.2},
        "fundamental_analyst": {"status": "running", "duration_s": 0.0},
        "sentiment_analyst": {"status": "waiting", "duration_s": 0.0},
        "risk_analyst": {"status": "waiting", "duration_s": 0.0},
        "report_writer": {"status": "waiting", "duration_s": 0.0},
        "critic_agent": {"status": "waiting", "duration_s": 0.0},
    }

    # Test initial render (0 revisions)
    dot_text = build_graph_dot(sample_states, revision_count=0)
    assert "digraph LangGraph" in dot_text
    assert "1. Data Gatherer" in dot_text
    assert "Done (0.5s)" in dot_text
    assert "Warning (1.2s)" in dot_text
    assert "Running..." in dot_text
    assert "REVISE" in dot_text
    assert "APPROVED" in dot_text

    # Test render when critic triggered a revision (e.g. 1x)
    rev_dot_text = build_graph_dot(sample_states, revision_count=1)
    assert "REVISE (1x)" in rev_dot_text
    assert "penwidth=2.0" in rev_dot_text


def test_build_vertical_graph_html():
    """Verify SVG/HTML vertical node graph rendering."""
    from ui.graph_view import build_vertical_graph_html

    sample_states = {
        "data_gatherer": {"status": "done", "duration_s": 0.8},
        "retrieval_agent": {"status": "running", "duration_s": 0.0},
    }
    html = build_vertical_graph_html(sample_states, revision_count=1, progress=0.3)
    assert "LangGraph Parallel" in html
    assert "1. Data Gatherer" in html
    assert "REVISE (1x)" in html
    assert "<svg" in html
    assert "0.8s" in html
