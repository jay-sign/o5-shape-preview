"""Argument hygiene shared by every workflow tool the agents call.

A model fills tool arguments from the user's words, so the edges matter: a negative seed is just another label
(numpy refuses it), and a value outside what the engine accepts should come back as a refusal the agent can read and
fix, not as a stack trace.
"""
from __future__ import annotations

import functools
import json
from typing import Callable


def forgiving(fn: Callable) -> Callable:
    """Wrap a workflow tool: seeds are made valid, and a ValueError from the engine becomes ``success: false`` with the reason."""

    @functools.wraps(fn)
    def tool(*args, **kwargs):
        if isinstance(kwargs.get("seed"), (int, float)) and not isinstance(kwargs["seed"], bool):
            kwargs["seed"] = abs(int(kwargs["seed"])) % (2 ** 32)
        try:
            return fn(*args, **kwargs)
        except ValueError as exc:
            return json.dumps({"success": False, "summary": f"Invalid input: {exc}"}, indent=2)

    return tool
