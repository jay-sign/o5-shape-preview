# Agent Tools

Unified agent capabilities repository for **o5 Shape Preview Headless**.

This package centralizes all tools available to AI agents:
- **General capabilities** (flat at root): File manipulation, precision editing, code search, command jobs, Python execution, multi-modal attachments, and web access.
- **Specialized capabilities** (subfolders): Contract validation (`experiment_design`) and surrogate intelligence (`surrogates`).
- **Context scoping**: Scope and companion AppData routing are bound transparently via `tool_scope`.

## Quick Start

```python
from tools import (
    tool_scope,
    file_tools,
    edit_tools,
    search_tools,
    experiment_design_tools,
    surrogate_tools,
)

# 1. Set the active project and experiment context
tool_scope.set_context(project=project, experiment=experiment)

# 2. Compose exactly the tools needed for the agent
agent.tools.include(
    file_tools,
    edit_tools,
    search_tools,
    experiment_design_tools,
    surrogate_tools,
)
```

## Security & Path Isolation

Public file paths, command working directories, search roots, edit targets,
attachments, and downloads resolve inside the project's visible directory.
Command logs and editor backups route automatically to the experiment's companion
AppData tree. This is a correctness boundary, not an operating-system sandbox;
untrusted code needs a container or equivalent OS-level isolation.

## Tool Catalog

| Collection | Location | Description & Important Boundaries |
| --- | --- | --- |
| `file_tools` | `tools/file_tools.py` | Directory listing, file metadata, safe copy/move/delete within project scope. |
| `edit_tools` | `tools/code_editor.py` | Creating/modifying code with syntax checks, atomic write, and automatic companion AppData backups. |
| `search_tools` | `tools/code_search.py` | Regex search, symbol lookup, structural outlines, line-chunk reader. |
| `shell_tools` | `tools/shell_tools.py` | Supervised command execution and async background jobs. Output logs route to companion AppData. |
| `python_tools` | `tools/python_tools.py` | Run short Python scripts in fresh supervised subprocesses. |
| `vision_tools` | `tools/vision_tools.py` | Multi-modal media attachment (images, PDFs, video). |
| `web_tools` | `tools/web_tools.py` | Web search and safe scraping (rejects private LANs, enforces size limits). |
| `experiment_design_tools` | `tools/experiment_design/` | Experiment contract verification (`validate_experiment_design`). |
| `surrogate_tools` | `tools/surrogates/` | 12 surrogate intelligence tools (fit, evaluate, predict, active learning, Pareto front). |
