"""
Where build progress goes.

Environment (shape.py) runs the workflow and announces what it is doing by
calling methods on a Reporter. The Reporter decides where that lands:

    ConsoleReporter  -> ANSI text on the terminal        (python shape.py)
    JsonReporter     -> JSON-RPC events + activity log   (server.py, Electron)

This is the seam that used to be missing. Before, server.py subclassed
Environment and re-implemented render_stream() and _run_tools() to emit JSON
instead of printing — so the tool-execution loop existed twice and every change
to the workflow had to be made in both copies, by hand. Now the loop exists once
and only the *output* varies.

To add a new destination (a log file, a test spy, a websocket), subclass
Reporter. Do not subclass Environment.
"""

import json
import sys
from pathlib import Path

try:
    from utils.json_utils import safe_json_dumps
except ImportError:
    _cur_dir = str(Path(__file__).parent.resolve())
    if _cur_dir not in sys.path:
        sys.path.insert(0, _cur_dir)
    from utils.json_utils import safe_json_dumps


# ── Value formatting ───────────────────────────────────────────────────────
# Shared by every reporter: tool args and results are arbitrarily large, and
# neither a terminal line nor a project.json entry should carry a 40 KB script
# body. Kept as module functions rather than Reporter methods so a reporter that
# formats differently can still reuse them.

def format_arg(value, max_len: int = 120) -> str:
    """Stringify a tool argument on one line, truncated."""
    if isinstance(value, str):
        text = " ".join(value.split())       # collapses newlines and tabs
    else:
        text = repr(value)

    return text if len(text) <= max_len else text[:max_len] + "..."


def format_result(result, val_max: int = 120) -> str:
    """
    Stringify a tool result, truncating per-value rather than as a whole.

    For dicts every key stays visible and only long string values get clipped,
    so the shape of the result is always readable even when the payload is huge.
    """
    output = getattr(result, "output", result)

    if isinstance(output, dict):
        parts = []
        for key, value in output.items():
            if isinstance(value, str):
                clean = value.strip().replace("\n", " ")
                shown = f'"{clean[:val_max]}..."' if len(clean) > val_max else f'"{clean}"'
            else:
                shown = safe_json_dumps(value)
            parts.append(f"{key}: {shown}")
        return "{" + ",  ".join(parts) + "}"

    if isinstance(output, str):
        text = output.strip().replace("\n", " ")
    else:
        text = repr(output)

    cap = val_max * 2
    return text if len(text) <= cap else text[:cap] + "..."


# ── The contract ───────────────────────────────────────────────────────────

class Reporter:
    """
    Every hook Environment calls to say something happened.

    All methods are no-ops by default, so a subclass only implements what it
    cares about, and adding a hook here never breaks an existing reporter.
    """

    def bind(self, env):
        """Called once at the end of Environment.__init__, before the build starts.

        Gives the reporter access to env.project_slug / env.project_dir, which
        aren't known until the Environment exists.
        """

    # -- Phases --
    def phase_started(self, phase: str, note: str = ""):
        """A new workflow phase is beginning (Design / Build / Review)."""

    def phase_progress(self, phase: str, note: str = "", detail: str = "", progress: float | None = None):
        """Update progress within the currently active workflow phase."""

    def phase_ended(self, phase: str | None = None, ok: bool = True):
        """Close the current workflow phase so UI state returns cleanly to its caller."""

    def step_progress(
        self,
        call_id: str | None = None,
        name: str = "",
        detail: str = "",
        progress: float | None = None,
        eta_s: float | None = None,
    ):
        """Report progress or a live heartbeat for a running tool call."""

    # -- Model output --
    def thought(self, topic: str):
        """The model published a reasoning topic."""

    def text(self, chunk: str):
        """A fragment of the model's visible answer. Arrives many times per turn."""

    def text_done(self):
        """The model finished a message and is not calling tools."""

    def stream_error(self, message: str):
        """The stream itself reported an error (not a tool failure)."""

    # -- Sub-agents --
    def design_step(self, kind: str, attempt: int, total: int, ok: bool, *,
                    seconds: float = 0.0, data: dict | None = None, error: str = ""):
        """A sub-agent trial build/render attempt finished."""

    # -- Tools --
    def tool_started(self, call_id: str, name: str, args: dict):
        """A tool call is about to run. call_id is unique for the whole build."""

    def tool_finished(self, call_id: str, name: str, *, elapsed: float | None = None,
                      result=None, error: str | None = None, skipped: bool = False):
        """
        The call identified by call_id is done.

        error is set when the tool reported a failure or raised; skipped is set
        when the call was a duplicate and its earlier result was reused.
        """

    # -- Other --
    def user_guidance(self, message: str):
        """A live human-in-the-loop directive arrived during generation."""

    def continuation_started(self, instruction: str, duration: float | None = None):
        """A project continuation/resumption phase was started with a user instruction."""

    def warning(self, message: str):
        """Something went wrong but the build continues."""

    def flush(self, force: bool = False):
        """Persist anything buffered. Called at least once when the build ends."""


# ── Terminal ───────────────────────────────────────────────────────────────

DIM = "\033[90m"
BLUE = "\033[34m"
GREEN = "\033[32m"
YELLOW = "\033[33m"
RED = "\033[91m"
CYAN = "\033[36m"
MAGENTA = "\033[35m"
BOLD = "\033[1m"
OFF = "\033[0m"


class ConsoleReporter(Reporter):
    """
    ANSI output for running a build from the terminal (`python shape.py`).

    Model text goes to stdout so it can be piped; everything structural goes to
    stderr so `python shape.py > scene.txt` yields just the model's prose.
    """

    def phase_started(self, phase, note=""):
        suffix = f" — {note}" if note else ""
        print(f"\n{CYAN}[{phase}]{OFF}{suffix}", file=sys.stderr, flush=True)

    def thought(self, topic):
        print(f"{DIM}[Thinking] {topic}{OFF}", file=sys.stderr, flush=True)

    def text(self, chunk):
        print(chunk, end="", flush=True)

    def text_done(self):
        print(flush=True)

    def stream_error(self, message):
        print(f"\n{RED}[Error] {message}{OFF}", file=sys.stderr, flush=True)

    def user_guidance(self, message):
        print(f"\n{MAGENTA}{BOLD}[User Directive]{OFF} {message}", file=sys.stderr, flush=True)

    def continuation_started(self, instruction, duration=None):
        dur_str = f" (resuming from {duration:.1f}s)" if duration else ""
        print(f"\n{GREEN}{BOLD}[Continuation]{OFF} {instruction}{dur_str}", file=sys.stderr, flush=True)

    def design_step(self, kind: str, attempt: int, total: int, ok: bool, *,
                    seconds: float = 0.0, data: dict | None = None, error: str = ""):
        took = f"({seconds:.2f}s)" if seconds else ""
        if ok:
            verts = data.get("vertices") if data else None
            extra = f" ({verts:,} verts)" if verts else ""
            print(f"  {GREEN}✓ [{kind}]{OFF} Attempt {attempt}/{total} {took}{extra}", file=sys.stderr, flush=True)
        else:
            print(f"  {YELLOW}⟳ [{kind}]{OFF} Attempt {attempt}/{total} {took} → {error[:80]}", file=sys.stderr, flush=True)

    def tool_started(self, call_id, name, args):
        shown = ", ".join(f"{k}={format_arg(v)}" for k, v in args.items())
        print(f"{BLUE}[Tool Call]{OFF} {BOLD}{name}{OFF}({shown})",
              file=sys.stderr, flush=True)

    def tool_finished(self, call_id, name, *, elapsed=None, result=None,
                      error=None, skipped=False):
        if skipped:
            print(f"  {YELLOW}⟳ {name}{OFF}  (deduped, skipped)",
                  file=sys.stderr, flush=True)
            return

        took = f"({elapsed:.2f}s)" if elapsed is not None else ""
        if error:
            print(f"  {RED}✗ {name}  {took}  → {error}{OFF}",
                  file=sys.stderr, flush=True)
        else:
            print(f"  {GREEN}✓ {name}  {took}  →{OFF} {format_result(result)}",
                  file=sys.stderr, flush=True)

    def warning(self, message):
        print(f"{YELLOW}[Warning] {message}{OFF}", file=sys.stderr, flush=True)
