"""Routing functions for conditional edges."""

from __future__ import annotations

from .state import AgentState, Route

_CLASSIFY_TARGETS: dict[str, str] = {
    Route.SIMPLE.value: "answer",
    Route.TOOL.value: "tool",
    Route.MISSING_INFO.value: "clarify",
    Route.RISKY.value: "risky_action",
    Route.ERROR.value: "retry",
}


def route_after_classify(state: AgentState) -> str:
    """Map classified route to the next graph node."""
    route = state.get("route") or Route.SIMPLE.value
    return _CLASSIFY_TARGETS.get(route, "answer")


def route_after_retry(state: AgentState) -> str:
    """Bounded retry: dead-letter once ``attempt`` reaches ``max_attempts``."""
    if int(state.get("attempt", 0)) >= int(state.get("max_attempts", 3)):
        return "dead_letter"
    return "tool"


def route_after_evaluate(state: AgentState) -> str:
    """Route failed tool output back through retry or to the answer node."""
    if state.get("evaluation_result") == "needs_retry":
        return "retry"
    return "answer"


def route_after_approval(state: AgentState) -> str:
    """Approved requests continue to the tool; rejected ones return to clarification."""
    approval = state.get("approval") or {}
    return "tool" if approval.get("approved") else "clarify"