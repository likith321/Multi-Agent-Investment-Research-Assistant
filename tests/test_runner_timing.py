"""Regression checks for durations of parallel and repeated graph nodes."""
from types import SimpleNamespace

import pytest

from ui import runner


@pytest.mark.parametrize("parallel_order", [
    ["fundamental_analyst", "risk_analyst", "sentiment_analyst"],
    ["sentiment_analyst", "fundamental_analyst", "risk_analyst"],
])
def test_stream_uses_agent_runtime_not_event_gap(monkeypatch, parallel_order):
    rows = []
    expected = {
        "fundamental_analyst": 0,
        "risk_analyst": 28508,
        "sentiment_analyst": 67219,
    }

    class FakeGraph:
        def stream(self, initial, **kwargs):
            # Completion events have no elapsed wall time between them, as when
            # parallel updates are buffered. Runtime must come from each agent.
            for name in parallel_order:
                rows.append({"agent": name, "duration_ms": expected[name]})
                yield {name: {}}
            for duration in (12000, 4500):
                rows.append({"agent": "report_writer", "duration_ms": duration})
                yield {"report_writer": {}}

        def get_state(self, config):
            return SimpleNamespace(values={})

    monkeypatch.setattr(runner, "app", FakeGraph())
    monkeypatch.setattr(runner, "_check_api_key", lambda: None)
    monkeypatch.setattr(runner, "get_audit_trail", lambda run_id: list(rows))
    monkeypatch.setattr(runner, "_build_final_result", lambda *args: {})
    monkeypatch.setattr(runner.time, "time", lambda: 1000.0)

    events = list(runner.stream_research_events("NVDA"))
    assert events[-1]["event"] == "complete"
    finishes = [event for event in events if event["event"] == "node_finish"]
    durations = {event["node_name"]: event["duration_s"] for event in finishes}
    assert durations["risk_analyst"] == 28.51
    assert durations["sentiment_analyst"] == 67.22
    assert durations["fundamental_analyst"] == 0.0
    writer_times = [event["duration_s"] for event in finishes
                    if event["node_name"] == "report_writer"]
    assert writer_times == [12.0, 4.5]
    assert events[-1]["node_states"]["risk_analyst"]["duration_s"] == 28.51
