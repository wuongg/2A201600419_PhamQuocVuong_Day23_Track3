"""Checkpointer adapter."""

from __future__ import annotations

import sqlite3


def build_checkpointer(kind: str = "memory", database_url: str | None = None) -> object | None:
    """Return a LangGraph checkpointer."""
    if kind == "none":
        return None
    if kind == "memory":
        from langgraph.checkpoint.memory import MemorySaver

        return MemorySaver()
    if kind == "sqlite":
        try:
            from langgraph.checkpoint.sqlite import SqliteSaver
        except ImportError as exc:
            raise RuntimeError(
                "SQLite checkpointer requires: pip install langgraph-checkpoint-sqlite",
            ) from exc

        path = database_url or "checkpoints.db"
        conn = sqlite3.connect(path, check_same_thread=False)
        conn.execute("PRAGMA journal_mode=WAL")
        saver = SqliteSaver(conn)
        if hasattr(saver, "setup"):
            saver.setup()
        return saver
    if kind == "postgres":
        try:
            from langgraph.checkpoint.postgres import PostgresSaver
        except ImportError as exc:
            raise RuntimeError(
                "Postgres checkpointer requires: pip install langgraph-checkpoint-postgres",
            ) from exc
        dsn = database_url or ""
        if not dsn:
            raise ValueError("Postgres checkpointer requires a non-empty database_url")
        return PostgresSaver.from_conn_string(dsn)
    raise ValueError(f"Unknown checkpointer kind: {kind}")
