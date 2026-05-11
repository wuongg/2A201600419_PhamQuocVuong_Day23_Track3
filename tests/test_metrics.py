from langgraph_agent_lab.metrics import metric_from_state, summarize_metrics
from langgraph_agent_lab.state import make_event


def test_metric_from_state_success() -> None:
    ev1 = make_event("intake", "completed", "ok")
    ev2 = make_event("answer", "completed", "ok")
    state = {
        "scenario_id": "S",
        "route": "simple",
        "final_answer": "ok",
        "events": [ev1, ev2],
        "errors": [],
    }
    metric = metric_from_state(state, expected_route="simple", approval_required=False)
    assert metric.success is True
    assert metric.nodes_visited == 2


def test_summarize_metrics() -> None:
    base = {"events": [], "errors": []}
    m1 = metric_from_state(
        {"scenario_id": "1", "route": "simple", "final_answer": "ok", **base},
        "simple",
        False,
    )
    m2 = metric_from_state(
        {"scenario_id": "2", "route": "tool", "final_answer": None, **base},
        "tool",
        False,
    )
    report = summarize_metrics([m1, m2])
    assert report.total_scenarios == 2
    assert 0 <= report.success_rate <= 1
