"""Write an exact, lightweight fingerprint of an evaluated mesh object.

Usage:
    blender --background file.blend --python tools/fingerprint_evaluated_mesh.py -- ObjectName output.json
"""

from __future__ import annotations

import hashlib
import json
import struct
import sys
from pathlib import Path

import bpy


def main() -> None:
    if "--" not in sys.argv or len(sys.argv) < sys.argv.index("--") + 3:
        raise SystemExit("Pass object name and output path after '--'.")
    index = sys.argv.index("--") + 1
    object_name = sys.argv[index]
    output = Path(sys.argv[index + 1]).resolve()
    object_ = bpy.data.objects.get(object_name)
    if object_ is None:
        raise SystemExit(f"No object named {object_name!r}.")
    depsgraph = bpy.context.evaluated_depsgraph_get()
    evaluated = object_.evaluated_get(depsgraph)
    mesh = evaluated.to_mesh()
    try:
        digest = hashlib.sha256()
        bounds_min = [float("inf")] * 3
        bounds_max = [float("-inf")] * 3
        for vertex in mesh.vertices:
            coord = vertex.co
            digest.update(struct.pack("<3f", *coord))
            for axis in range(3):
                bounds_min[axis] = min(bounds_min[axis], coord[axis])
                bounds_max[axis] = max(bounds_max[axis], coord[axis])
        report = {
            "object": object_name,
            "vertices": len(mesh.vertices),
            "edges": len(mesh.edges),
            "polygons": len(mesh.polygons),
            "bounds_min": bounds_min,
            "bounds_max": bounds_max,
            "vertex_coordinate_sha256": digest.hexdigest(),
        }
    finally:
        evaluated.to_mesh_clear()
    output.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
