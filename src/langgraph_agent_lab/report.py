"""Report generation helper."""

from __future__ import annotations

from pathlib import Path

from .metrics import MetricsReport


def render_report(metrics: MetricsReport) -> str:
    """Build a lab report body with a metrics table and scenario breakdown."""
    lines = [
        "# Day 08 Lab Report",
        "",
        "## 1. Team / student",
        "",
        "- Name: *(fill in)*",
        "- Repo/commit: *(fill in)*",
        "- Date: 2026-05-11",
        "",
        "## 2. Architecture",
        "",
        "The graph follows the lab wiring: **START → intake → classify**, then conditional "
        "edges for **simple** (direct answer), **tool** (tool → evaluate → answer with optional "
        "retry loop), **missing_info** (clarify), **risky** (risky_action → approval → tool → "
        "evaluate → answer), and **error** (retry → tool → evaluate with bounded attempts and "
        "dead-letter exhaustion). Every branch ends at **finalize → END**. Classification uses "
        "keyword priority: risky, tool, vague short queries, error signals, then simple default.",
        "",
        "## 3. State schema",
        "",
        "| Field | Reducer | Why |",
        "|---|---|---|",
        "| thread_id, route, attempt, max_attempts | overwrite | latest run snapshot |",
        "| should_retry | overwrite | scenario-driven retry policy |",
        "| final_answer, approval, evaluation_result | overwrite | single current outcome |",
        "| messages, tool_results, errors, events | append (`add`) | audit trail & accumulation |",
        "",
        "## 4. Scenario results",
        "",
        f"- Total scenarios: **{metrics.total_scenarios}**",
        f"- Success rate: **{metrics.success_rate:.2%}**",
        f"- Average nodes visited: **{metrics.avg_nodes_visited:.2f}**",
        f"- Total retries: **{metrics.total_retries}**",
        f"- Total interrupts (approval nodes logged): **{metrics.total_interrupts}**",
        "",
        "| Scenario | Expected route | Actual route | Success | Retries | Interrupts |",
        "|---|---|---|:-:|---:|---:|",
    ]

    for sm in metrics.scenario_metrics:
        lines.append(
            f"| {sm.scenario_id} | {sm.expected_route} | {sm.actual_route or ''} | "
            f"{'✓' if sm.success else '✗'} | {sm.retry_count} | {sm.interrupt_count} |"
        )

    lines.extend(
        [
            "",
            "## 5. Failure analysis",
            "",
            "1. **Retry or tool failure**: Error-route scenarios simulate transient `ERROR:` "
            "tool output until `attempt` reaches `max_attempts - 1`, then succeed; if "
            "`max_attempts` is exhausted (including `max_attempts=1` dead-letter samples), the "
            "graph routes to **dead_letter**.",
            "2. **Risky action without approval**: Mock HITL approves by default; with "
            "`LANGGRAPH_INTERRUPT=true`, human input can reject and the graph returns to "
            "**clarify** instead of executing the tool.",
            "",
            "## 6. Persistence / recovery evidence",
            "",
            "- **memory**: `MemorySaver` for CI and local runs (`thread_id` passed via "
            "`configurable`).",
            "- **sqlite**: `SqliteSaver` on a WAL-mode `sqlite3` connection; call `setup()` "
            "when available so checkpoints are materialized.",
            "",
            "## 7. Extension work",
            "",
            "Optional: Postgres checkpointer (`langgraph-checkpoint-postgres`), LangGraph "
            "`interrupt()` for real HITL, or `get_state_history()` time-travel demos.",
            "",
            "## 8. Improvement plan",
            "",
            "Next steps: replace keyword routing with a small classifier model, add structured "
            "tool outputs (JSON) and schema validation in **evaluate**, and wire real ticket "
            "IDs into metrics export.",
            "",
        ]
    )

    return "\n".join(lines)


def write_report(metrics: MetricsReport, output_path: str | Path) -> None:
    path = Path(output_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(render_report(metrics), encoding="utf-8")
