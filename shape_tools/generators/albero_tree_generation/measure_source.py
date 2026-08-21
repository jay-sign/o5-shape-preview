"""Read-only reference measurement used to validate the reconstructed tree."""

from __future__ import annotations

import bpy


obj = bpy.data.objects["BezierCurve"]
bpy.context.view_layer.update()
evaluated = obj.evaluated_get(bpy.context.evaluated_depsgraph_get())
mesh = evaluated.to_mesh()
try:
    bounds = [
        [min(vertex.co[axis] for vertex in mesh.vertices), max(vertex.co[axis] for vertex in mesh.vertices)]
        for axis in range(3)
    ]
    print(f"SOURCE vertices={len(mesh.vertices)} edges={len(mesh.edges)} faces={len(mesh.polygons)} bounds={bounds}")
finally:
    evaluated.to_mesh_clear()
