"""Smoke-test the standalone Albero API in Blender's empty startup scene."""

from __future__ import annotations

import bpy
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from albero_api import create_tree


tree = create_tree(
    name="Rebuilt_Albero",
    height=17.30000114440918,
    parameters={"branch_count": 37, "leaf_count": 97, "wind_enabled": True},
)
bpy.context.view_layer.update()
evaluated = tree.object.evaluated_get(bpy.context.evaluated_depsgraph_get())
mesh = evaluated.to_mesh()
try:
    if not mesh.vertices or not mesh.polygons:
        raise RuntimeError("Rebuilt tree evaluated to empty geometry")
    bounds = [
        [min(vertex.co[axis] for vertex in mesh.vertices), max(vertex.co[axis] for vertex in mesh.vertices)]
        for axis in range(3)
    ]
    print(f"REBUILD_OK vertices={len(mesh.vertices)} edges={len(mesh.edges)} faces={len(mesh.polygons)} bounds={bounds}")
finally:
    evaluated.to_mesh_clear()
