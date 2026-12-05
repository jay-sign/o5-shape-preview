"""Production Artifact & Presentation Tools (backed by canonical ``o5_studio`` in ``libs/``).

Every tool writes within the sandboxed workspace (automatically scoped to the
active experiment via ``tool_scope`` when ``root`` is ``None``).
"""
from __future__ import annotations

import sys
import libs_path  # noqa: F401
import o5_studio as _o5
from o5_studio import (
    HAVE_AI,
    THEMES,
    ToolCollection,
    ToolResponse,
    Workspace,
    catalogue,
    catalog,
    charts,
    colorlab,
    deck,
    design,
    designtools,
    diagrams,
    fonts,
    interactive,
    media,
    publish_results,
    qa,
    report,
    results,
    scene,
    story,
    tables,
    visuals,
    _core,
)

# Preserve submodule import paths like `from tools.artifacts._core import Workspace`
# and `from tools.artifacts import media` without duplicating files on disk.
_SUBMODULES = {
    "_core": _core,
    "catalog": catalog,
    "charts": charts,
    "colorlab": colorlab,
    "deck": deck,
    "design": design,
    "designtools": designtools,
    "diagrams": diagrams,
    "fonts": fonts,
    "interactive": interactive,
    "media": media,
    "qa": qa,
    "report": report,
    "results": results,
    "scene": scene,
    "story": story,
    "tables": tables,
    "visuals": visuals,
}
for _sub_name, _sub_mod in _SUBMODULES.items():
    sys.modules[f"{__name__}.{_sub_name}"] = _sub_mod

GROUPS = _o5.GROUPS


def build_toolkit(root=None, include=None) -> list:
    """One ToolCollection per group, sharing a sandboxed Workspace at root (defaults to active tool_scope)."""
    ws = root if isinstance(root, Workspace) else Workspace(root)
    return _o5.build_toolkit(ws, include=include)


def tool_names(root=None) -> dict:
    ws = root if isinstance(root, Workspace) else Workspace(root)
    return {n: sorted(GROUPS[n].build(ws).funcs) for n in GROUPS}


default_ws = Workspace()

catalog_tools = catalog.build(default_ws, [n for n in GROUPS if n not in ("catalog", "qa")])
design_tools = designtools.build(default_ws)
chart_tools = charts.build(default_ws)
diagram_tools = diagrams.build(default_ws)
interactive_tools = interactive.build(default_ws)
visuals_tools = visuals.build(default_ws)
table_tools = tables.build(default_ws)
deck_tools = deck.build(default_ws)
story_tools = story.build(default_ws)
report_tools = report.build(default_ws)
media_tools = media.build(default_ws)
qa_tools = qa.build(default_ws)

artifact_tools = (
    catalog_tools
    + design_tools
    + chart_tools
    + visuals_tools
    + table_tools
    + deck_tools
    + story_tools
    + report_tools
    + media_tools
)

__all__ = [
    "build_toolkit",
    "tool_names",
    "publish_results",
    "Workspace",
    "ToolCollection",
    "ToolResponse",
    "THEMES",
    "resolve",
    "catalogue",
    "HAVE_AI",
    "catalog_tools",
    "design_tools",
    "chart_tools",
    "diagram_tools",
    "interactive_tools",
    "visuals_tools",
    "table_tools",
    "deck_tools",
    "story_tools",
    "report_tools",
    "media_tools",
    "qa_tools",
    "artifact_tools",
]

resolve = _o5.resolve
