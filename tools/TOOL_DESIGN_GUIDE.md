# Making tools for `ai.Agent`

A tool is just a normal synchronous Python function that an agent can call.
The library reads its function name, type annotations, and docstring to build
the tool definition for the model.

This guide uses tiny file examples because they make the pattern obvious. The
same pattern works for any custom capability.

## The smallest tool

```python
from pathlib import Path

from ai import ToolCollection


file_tools = ToolCollection()


@file_tools
def read_text(path: str) -> dict:
    """Read a UTF-8 text file.

    Args:
        path: Path to the file to read.
    """
    file = Path(path)
    if not file.is_file():
        return {"ok": False, "error": "file_not_found", "path": path}

    return {"ok": True, "path": str(file), "text": file.read_text(encoding="utf-8")}
```

Add the collection to an agent:

```python
agent.tools.include(file_tools)
```

The model now has a tool called `read_text`. It sees the first paragraph of
the docstring, the `path` argument, and that `path` is a required string.

## How the library turns a function into a tool

```python
@file_tools
def write_text(path: str, text: str, overwrite: bool = False) -> dict:
    """Create a UTF-8 text file.

    Args:
        path: File path to create.
        text: Complete text to write to the file.
        overwrite: Replace the file if it already exists.
    """
    ...
```

| Python code | What the model receives |
| --- | --- |
| `write_text` | Tool name |
| First docstring paragraph | What the tool does |
| `Args:` descriptions | Help for each argument |
| `str`, `int`, `bool`, `list[str]` | Input schema |
| No default | Required input |
| A default such as `False` | Optional input with a default |

Write names as `verb_noun`: `read_text`, `list_files`, `write_text`,
`delete_file`, `start_export`, `get_export_status`. Avoid vague names such as
`run`, `process`, `handle`, or `do`.

## Return simple, stable dictionaries

Tools may return strings, lists, numbers, or dictionaries. For most custom
tools, a dictionary is clearest because the model can reliably inspect it.

```python
@file_tools
def write_text(path: str, text: str, overwrite: bool = False) -> dict:
    """Create a UTF-8 text file.

    Args:
        path: File path to create.
        text: Complete text to write to the file.
        overwrite: Replace the file if it already exists.
    """
    file = Path(path)
    if file.exists() and not overwrite:
        return {
            "ok": False,
            "error": "file_exists",
            "path": path,
            "message": "Set overwrite to true to replace this file.",
        }

    file.parent.mkdir(parents=True, exist_ok=True)
    file.write_text(text, encoding="utf-8")
    return {"ok": True, "path": str(file), "bytes_written": len(text.encode())}
```

For normal, expected problems, return `ok: False` with a short error code and
enough context for the agent to recover. If the code itself breaks
unexpectedly, raising an exception is fine: the library catches it and sends
the error back to the model.

Do not return enormous content. Add `limit`, `offset`, or a separate detail
tool instead.

## Attach a file when the model needs to see it

A path in a dictionary tells the model where the file is. It does not attach
the file. Use `ToolResponse` if the model should inspect the actual artifact.

```python
from ai import ToolResponse


@file_tools
def create_text_copy(path: str, destination: str) -> ToolResponse:
    """Copy a text file and attach the copy for inspection.

    Args:
        path: Existing UTF-8 text file to copy.
        destination: Path for the copied file.
    """
    source = Path(path)
    target = Path(destination)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(source.read_text(encoding="utf-8"), encoding="utf-8")

    return ToolResponse(
        output={"ok": True, "path": str(target)},
        files=[str(target)],
    )
```

Use attachments for a file the model needs to read, view, or hear—not simply
because it was created.

## Keep tools narrow and safe

The model can call a tool with bad input. Validate inside the tool even when
the type annotation looks correct.

```python
ROOT = Path("allowed_folder").resolve()


def inside_root(path: str) -> Path:
    resolved = (ROOT / path).resolve()
    try:
        resolved.relative_to(ROOT)
    except ValueError as error:
        raise ValueError("path must stay inside the allowed folder") from error
    return resolved


@file_tools
def delete_text(path: str, confirm: bool = False) -> dict:
    """Permanently delete one text file after explicit confirmation.

    Args:
        path: Path of the file to delete inside the allowed folder.
        confirm: Must be true before the file is deleted.
    """
    if not confirm:
        return {"ok": False, "error": "confirmation_required"}

    file = inside_root(path)
    if not file.is_file():
        return {"ok": False, "error": "file_not_found", "path": path}

    file.unlink()
    return {"ok": True, "deleted_path": path}
```

Good rules:

- Give a tool one clear job.
- Validate paths, IDs, ranges, and formats at runtime.
- Put limits on bytes, result count, time, and recursion.
- Keep destructive actions separate and require an explicit input such as
  `confirm=True` when appropriate.
- Prefer specific structured inputs over arbitrary code, shell text, or URLs.
- Return IDs, paths, counts, state, and warnings—not raw logs or hidden state.

## Tools with application state

If a tool needs a service, client, or per-run state, make the collection in a
factory. This avoids one global object being accidentally shared by different
agents or tests.

```python
from ai import ToolCollection


def make_tools(store) -> ToolCollection:
    tools = ToolCollection()

    @tools
    def get_text(name: str) -> dict:
        """Read text saved under a name.

        Args:
            name: Name of the saved text.
        """
        text = store.get(name)
        if text is None:
            return {"ok": False, "error": "not_found", "name": name}
        return {"ok": True, "name": name, "text": text}

    return tools


agent.tools.include(make_tools(store))
```

The agent only sees `get_text`; it never needs to know how `store` works.

## Work that takes a long time

Tool handlers are synchronous. For long work, do not block one tool call for a
long time. Start work, return an ID, then expose status, result, and cancel
tools.

```python
@file_tools
def start_copy(source: str, destination: str) -> dict:
    """Start a copy operation and return its job ID.

    Args:
        source: Source file path.
        destination: Destination file path.
    """
    job = jobs.start_copy(source, destination)
    return {"ok": True, "job_id": job.id, "state": "running"}


@file_tools
def get_copy_status(job_id: str) -> dict:
    """Return current progress for a copy operation.

    Args:
        job_id: Job ID returned by start_copy.
    """
    return jobs.status(job_id)


@file_tools
def cancel_copy(job_id: str) -> dict:
    """Request cancellation of a running copy operation.

    Args:
        job_id: Job ID returned by start_copy.
    """
    return jobs.cancel(job_id)
```

Make status and cancellation safe to call repeatedly. Starting an identical
job should also be deliberate: either reuse it or return a clear duplicate
error.

## Run tools automatically or manually

For low-risk tools, let the library handle the loop:

```python
response = agent.ask("Complete the request.", auto_execute=True)
```

For approval, custom logging, or higher-risk operations, run the loop yourself:

```python
response = agent.ask("Complete the request.")

while response.has_tool_calls:
    results = agent.tools.run_all(response.tool_calls)
    response = agent.tools.respond(results, context=response)
```

The automatic loop has a limit of `agent.tools.max_loops` (10 by default).
`run_all()` runs synchronously and deduplicates identical calls in the same
model response, so do not depend on an identical call being performed twice.

With `stream=True`, consume the stream first, then use its `tool_calls` and
`agent.tools.respond(...)`. Streaming cannot use `auto_execute=True`.

## Check what the model will receive

After registering tools, inspect their generated schemas:

```python
agent.tools.include(file_tools)

print(agent.tools.list())
print(agent.tools.get("read_text"))
```

Check the tool name, its description, required inputs, defaults, and input
types. This catches most tool mistakes before asking a model to call it.

## Quick checklist

Before adding a tool, check that:

- the name is a clear `verb_noun` action;
- the docstring says what it does and every argument has an `Args:` description;
- inputs are typed and validated at runtime;
- output is small, structured, and useful for the next decision;
- side effects are explicit and limited;
- long work has start/status/result/cancel tools;
- the tool is only included on agents that need it; and
- you tested both the Python function and `agent.tools.get("tool_name")`.
