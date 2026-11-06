"""Compatibility import for supervised Python execution.

The previous implementation evaluated code inside the host process and called
that a sandbox.  That was unsafe and could not reliably stop timed-out code.
Use ``run_python`` instead; it runs a fresh interpreter through the canonical
command-job engine.
"""
from .python_command_tools import python_tools, run_python

__all__ = ["python_tools", "run_python"]
