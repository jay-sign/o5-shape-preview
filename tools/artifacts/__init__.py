"""Production Artifact & Presentation Tools (o5_studio v3).
=========================================================

Standalone, design-system-driven tools for agents to produce publication-grade
charts, diagrams, interactive HTML visuals, PowerPoint slide decks, self-contained
HTML reports, and media, plus deterministic QA tools and on-demand tool introspection.

Every tool writes within the sandboxed workspace (automatically scoped to the
active experiment via tool_scope when root is None).
"""
from __future__ import annotations
from ._core import HAVE_AI, ToolCollection, ToolResponse, Workspace
from .design import THEMES, resolve, catalogue
from . import charts, tables, media, qa, report, deck, story, designtools, catalog, visuals, diagrams, interactive

GROUPS = {
    "catalog": catalog,
    "design": designtools,
    "charts": charts,
    "diagrams": diagrams,
    "interactive": interactive,
    "visuals": visuals,
    "tables": tables,
    "deck": deck,
    "story": story,
    "report": report,
    "media": media,
    "qa": qa,
}


def build_toolkit(root=None, include=None) -> list:
    """One ToolCollection per group, sharing a sandboxed Workspace at root (defaults to active tool_scope)."""
    ws = Workspace(root) if not isinstance(root, Workspace) else root
    names = list(include) if include else list(GROUPS)
    bad = [n for n in names if n not in GROUPS]
    if bad:
        raise ValueError(f"unknown groups {bad}; choose from {list(GROUPS)}")
    return [
        GROUPS[n].build(ws, [x for x in names if x != "catalog"])
        if n == "catalog"
        else GROUPS[n].build(ws)
        for n in names
    ]


def tool_names(root=None) -> dict:
    ws = Workspace(root) if not isinstance(root, Workspace) else root
    return {n: sorted(GROUPS[n].build(ws).funcs) for n in GROUPS}


# Pre-built standard collections dynamically bound to tool_scope
default_ws = Workspace()

catalog_tools = catalog.build(default_ws)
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

# Unified artifact generation tool collection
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
    # Factory & introspectors
    "build_toolkit",
    "tool_names",
    # Core types
    "Workspace",
    "ToolCollection",
    "ToolResponse",
    "THEMES",
    "resolve",
    "catalogue",
    "HAVE_AI",
    # Pre-built collections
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
