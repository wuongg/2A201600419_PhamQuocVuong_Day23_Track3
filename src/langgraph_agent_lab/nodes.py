"""Node skeletons for the LangGraph workflow.

Each function should be small, testable, and return a partial state update. Avoid mutating the
input state in place.
"""

from __future__ import annotations

import re

from .state import AgentState, ApprovalDecision, Route, make_event

# Priority: risky → tool → missing_info → error → simple (README routing table)
_RISKY_KW = ("refund", "delete", "send", "cancel", "remove", "revoke")
_TOOL_KW = ("status", "order", "lookup", "check", "track", "find", "search")
_ERROR_SUBSTR = ("timeout", "crash", "unavailable")
_ERROR_TOKENS = frozenset(
    {
        "fail",
        "fails",
        "failed",
        "failing",
        "failure",
        "error",
        "errors",
        "timeout",
        "crash",
        "crashed",
        "unavailable",
    }
)
_VAGUE_PRONOUNS = frozenset({"it", "this", "that", "them", "these", "those"})


def _has_keyword(text: str, keywords: tuple[str, ...]) -> bool:
    """Whole-token / bounded match so substrings like *item* do not trigger *it*."""
    t = text.lower()
    for kw in keywords:
        if re.search(rf"(?<![a-z0-9]){re.escape(kw)}(?![a-z0-9])", t):
            return True
    return False


def _alnum_tokens(text: str) -> list[str]:
    return re.findall(r"[a-z0-9]+", text.lower())


def _error_route_signals(query: str) -> bool:
    """Match error/failure semantics without substring false positives (e.g. *terror*)."""
    tokens = set(_alnum_tokens(query))
    if tokens & _ERROR_TOKENS:
        return True
    q = query.lower()
    return any(sub in q for sub in _ERROR_SUBSTR)


def intake_node(state: AgentState) -> dict:
    """Normalize raw query into state fields."""
    raw = state.get("query", "")
    query = re.sub(r"\s+", " ", raw).strip()
    return {
        "query": query,
        "messages": [f"intake:{query[:40]}"],
        "events": [make_event("intake", "completed", "query normalized")],
    }


def classify_node(state: AgentState) -> dict:
    """Classify the query into a route using keyword priority from the lab spec."""
    query = state.get("query", "")
    tokens = _alnum_tokens(query)
    route = Route.SIMPLE
    risk_level = "low"

    if _has_keyword(query, _RISKY_KW):
        route = Route.RISKY
        risk_level = "high"
    elif _has_keyword(query, _TOOL_KW):
        route = Route.TOOL
        risk_level = "low"
    elif len(tokens) < 5 and _VAGUE_PRONOUNS.intersection(tokens):
        route = Route.MISSING_INFO
        risk_level = "low"
    elif _error_route_signals(query):
        route = Route.ERROR
        risk_level = "medium"

    return {
        "route": route.value,
        "risk_level": risk_level,
        "events": [make_event("classify", "completed", f"route={route.value}")],
    }


def ask_clarification_node(state: AgentState) -> dict:
    """Ask for missing information instead of hallucinating."""
    q = (state.get("query") or "").strip()
    if state.get("approval") and not (state.get("approval") or {}).get("approved", True):
        question = (
            "The proposed action was not approved. Please describe what you want changed "
            "or provide missing details so we can continue."
        )
    elif q:
        question = (
            f'Your message ("{q[:80]}") is too vague. '
            "What item, account, or order ID should we use, and what outcome do you want?"
        )
    else:
        question = "Please provide the order id, account, or other details we should act on."
    return {
        "pending_question": question,
        "final_answer": question,
        "events": [make_event("clarify", "completed", "missing information requested")],
    }


def tool_node(state: AgentState) -> dict:
    """Call a mock tool with transient errors for retry demos."""
    attempt = int(state.get("attempt", 0))
    route = state.get("route", "")
    max_attempts = int(state.get("max_attempts", 3))
    should_retry = bool(state.get("should_retry", False))
    sid = state.get("scenario_id", "unknown")

    transient = (
        route == Route.ERROR.value
        and should_retry
        and max_attempts > 1
        and attempt < max_attempts - 1
    )
    if transient:
        result = f"ERROR: transient failure attempt={attempt} scenario={sid}"
    else:
        result = f"mock-tool-result for scenario={sid}"

    return {
        "tool_results": [result],
        "events": [make_event("tool", "completed", f"tool executed attempt={attempt}")],
    }


def risky_action_node(state: AgentState) -> dict:
    """Prepare a risky action for approval."""
    q = (state.get("query") or "").strip()
    proposal = (
        f"Proposed high-risk change derived from ticket: {q[:120]}. "
        "Verify customer identity and policy before executing."
    )
    return {
        "proposed_action": proposal,
        "events": [make_event("risky_action", "pending_approval", "approval required")],
    }


def approval_node(state: AgentState) -> dict:
    """Human approval step with optional LangGraph interrupt()."""
    import os

    if os.getenv("LANGGRAPH_INTERRUPT", "").lower() == "true":
        from langgraph.types import interrupt

        value = interrupt({
            "proposed_action": state.get("proposed_action"),
            "risk_level": state.get("risk_level"),
        })
        if isinstance(value, dict):
            decision = ApprovalDecision(**value)
        else:
            decision = ApprovalDecision(approved=bool(value))
    else:
        decision = ApprovalDecision(approved=True, comment="mock approval for lab")
    return {
        "approval": decision.model_dump(),
        "events": [make_event("approval", "completed", f"approved={decision.approved}")],
    }


def retry_or_fallback_node(state: AgentState) -> dict:
    """Record a retry attempt with simple backoff metadata."""
    attempt = int(state.get("attempt", 0)) + 1
    backoff_ms = min(10_000, 250 * (2 ** (attempt - 1)))
    errors = [f"transient failure attempt={attempt}"]
    return {
        "attempt": attempt,
        "errors": errors,
        "events": [
            make_event(
                "retry",
                "completed",
                "retry attempt recorded",
                attempt=attempt,
                backoff_ms=backoff_ms,
            )
        ],
    }


def answer_node(state: AgentState) -> dict:
    """Produce a final response grounded in tools and approval when present."""
    approval = state.get("approval") or {}
    tool_results = state.get("tool_results", []) or []
    q = (state.get("query") or "").strip()

    if tool_results and approval.get("approved"):
        answer = (
            f"Approved action completed. Latest tool output: {tool_results[-1]}. "
            f"(Original request: {q[:100]})"
        )
    elif tool_results:
        answer = f"Result: {tool_results[-1]} (request: {q[:100]})"
    elif q:
        answer = f"Here is a concise answer for your support request: {q[:200]}"
    else:
        answer = "This is a safe mock answer."

    return {
        "final_answer": answer,
        "events": [make_event("answer", "completed", "answer generated")],
    }


def evaluate_node(state: AgentState) -> dict:
    """Evaluate tool results — gate for the retry loop."""
    tool_results = state.get("tool_results", []) or []
    latest = tool_results[-1] if tool_results else ""
    if "ERROR" in latest.upper():
        return {
            "evaluation_result": "needs_retry",
            "events": [
                make_event("evaluate", "completed", "tool result indicates failure, retry needed"),
            ],
        }
    return {
        "evaluation_result": "success",
        "events": [make_event("evaluate", "completed", "tool result satisfactory")],
    }


def dead_letter_node(state: AgentState) -> dict:
    """Log unresolvable failures for manual review."""
    sid = state.get("scenario_id", "unknown")
    return {
        "final_answer": (
            f"Scenario {sid}: could not be completed after maximum retry attempts. "
            "Logged for manual review / dead-letter handling."
        ),
        "events": [
            make_event(
                "dead_letter",
                "completed",
                f"max retries exceeded, attempt={state.get('attempt', 0)}",
                scenario_id=sid,
            )
        ],
    }


def finalize_node(state: AgentState) -> dict:
    """Finalize the run and emit a final audit event."""
    return {"events": [make_event("finalize", "completed", "workflow finished")]}
