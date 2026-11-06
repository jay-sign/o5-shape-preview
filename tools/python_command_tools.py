"""Python execution built on the supervised command engine.

This deliberately does not pretend to sandbox Python or persist arbitrary
objects between calls.  Python code has the same authority as a command run by
the agent, and receives the same timeout, output, logging, and cancellation
behaviour.
"""
from __future__ import annotations

import sys

from ai import ToolCollection
from .shell_tools import _engine


python_tools = ToolCollection()


@python_tools
def run_python(code: str, cwd: str = ".", temp: bool = False, timeout_s: int = 30) -> dict:
    """Run a short Python program as a supervised command.

    Use this for calculations, data conversion, or small validation scripts
    that need Python libraries. Code runs in a fresh interpreter, so state is
    never silently retained between calls. It is not an OS sandbox: use only
    with the same trust level as run_command. Returns structured stdout,
    stderr, exit state, and a command-job log.

    Args:
        code: Python source code string to evaluate.
        cwd: Working directory (defaults to ".").
        temp: If True, executes inside the experiment's temporary AppData directory.
        timeout_s: Execution timeout in seconds.
    """
    if not isinstance(code, str) or not code.strip():
        return {"success": False, "error_type": "invalid_request", "error": "code must be non-empty"}
    target_cwd = "temp" if temp and cwd == "." else cwd
    try:
        return _engine.run([sys.executable, "-c", code], cwd=target_cwd, timeout_s=timeout_s)
    except ValueError as exc:
        return {"success": False, "error_type": "invalid_request", "error": str(exc)}


__all__ = ["python_tools"]
