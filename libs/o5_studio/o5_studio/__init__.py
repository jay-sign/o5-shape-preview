"""o5_studio: standalone tools for agents that make charts, tables, decks, reports and media, and check them.

    from o5_studio import build_toolkit
    for collection in build_toolkit("workspace_dir"):      # also build_toolkit(root, include=["charts", "deck"])
        agent.tools.include(collection)

Every tool follows the ai.Agent tool guide: verb_noun names, typed arguments, an Args section for each argument, small structured dictionaries
(ok / error / message), ToolResponse when a file must be seen, and all paths confined to the workspace root."""
from __future__ import annotations
import tempfile
from ._core import HAVE_AI, ToolCollection, ToolResponse, Workspace
from .design import THEMES, resolve, catalogue
from .results import publish_results
from . import charts, tables, media, qa, report, deck, story, designtools, catalog, visuals, diagrams, interactive, fonts, design, colorlab, scene, results

GROUPS = {
    "catalog": catalog,
    "design": designtools,
    "charts": charts,
    "visuals": visuals,
    "tables": tables,
    "media": media,
    "qa": qa,
    "report": report,
    "deck": deck,
    "story": story,
}


def build_toolkit(root=None, include=None) -> list:
    """One ToolCollection per group, all sharing a sandboxed Workspace at root (or active tool_scope when root is None)."""
    ws = root if isinstance(root, Workspace) else Workspace(root)
    names = list(include) if include else list(GROUPS)
    bad = [n for n in names if n not in GROUPS]
    if bad:
        raise ValueError(f"unknown groups {bad}; choose from {list(GROUPS)}")
    return [GROUPS[n].build(ws, [x for x in names if x != "catalog"]) if n == "catalog" else GROUPS[n].build(ws) for n in names]


def tool_names(root: str | None = None) -> dict:
    probe = Workspace(root or str(tempfile.gettempdir()))
    return {n: sorted(GROUPS[n].build(probe).funcs) for n in GROUPS}


__all__ = ["build_toolkit", "tool_names", "publish_results", "Workspace", "ToolCollection", "ToolResponse", "THEMES", "resolve", "catalogue", "HAVE_AI"]
