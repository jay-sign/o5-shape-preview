"""
The one seam between this package and the general toolkit.

:mod:`stgtree` is the Stylized Tree Generator specifically; :mod:`blendkit` is
the workflow-agnostic machinery that extracted it and can replay any captured
graph.  Everything ``stgtree`` borrows from it passes through here, so the
coupling is one import away from being swapped or vendored.

The two packages ship side by side in ``python_api/``.  If you copy ``stgtree``
somewhere else, take ``blendkit`` along.
"""
from __future__ import annotations

try:
    from blendkit.rebuild import (RebuildReport, apply_modifiers,
                                  populate_node_tree, rebuild_material,
                                  rebuild_mesh)
except ImportError as exc:                                  # pragma: no cover
    raise ImportError(
        "stgtree needs the sibling 'blendkit' package to replay the captured "
        "node graphs. Run from the directory that holds both (python_api/), or "
        "put that directory on sys.path."
    ) from exc

__all__ = ["RebuildReport", "populate_node_tree", "rebuild_material",
           "rebuild_mesh", "apply_modifiers"]
