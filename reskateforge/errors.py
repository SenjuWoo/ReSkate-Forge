"""Errors that carry a fix and the exact next command, for agents and humans."""

from __future__ import annotations

PROG = "reskate-forge"


def hinted(exc: BaseException, fix: str, next_command: str) -> BaseException:
    """Attach a one-line fix and the next command to a built-in exception."""
    exc.fix = fix  # type: ignore[attr-defined]
    exc.next = next_command  # type: ignore[attr-defined]
    return exc


def envelope(exc: BaseException, action: str | None) -> dict:
    """The JSON error envelope: error, fix and next (one command, not a listing)."""
    fix = getattr(exc, "fix", None) or "Check the arguments and paths against the command help."
    default_next = f"{PROG} {action} --help" if action else f"{PROG} --help"
    return {"error": str(exc), "fix": fix, "next": getattr(exc, "next", None) or default_next}
