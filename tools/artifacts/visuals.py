"""Visuals group: static diagrams (flow, sequence, timeline) and interactive pages (explorable diagram, hover charts). One ToolCollection."""
from . import diagrams, interactive
from ._core import ToolCollection, Workspace


def build(root) -> ToolCollection:
    ws = root if isinstance(root, Workspace) else Workspace(root); tc = ToolCollection()
    for mod in (diagrams, interactive):
        for fn in mod.build(ws).funcs.values(): tc(fn)
    return tc
