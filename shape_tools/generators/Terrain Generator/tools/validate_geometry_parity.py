"""Compare the inspected source terrain with a fresh API-built terrain.

Run against the source blend.  The reconstruction is created in memory only;
the source file is never modified.
"""

from __future__ import annotations

import sys
from pathlib import Path

import bpy

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT / "python"))

from terrain_generator import TerrainConfig, TerrainTexturePaths, create_terrain_object  # noqa: E402


def evaluated_coordinates(object_: bpy.types.Object) -> list[tuple[float, float, float]]:
    depsgraph = bpy.context.evaluated_depsgraph_get()
    evaluated = object_.evaluated_get(depsgraph)
    mesh = evaluated.to_mesh()
    try:
        return [tuple(vertex.co) for vertex in mesh.vertices]
    finally:
        evaluated.to_mesh_clear()


def main() -> None:
    source = bpy.data.objects.get("terrain")
    if source is None:
        raise SystemExit("Expected source object 'terrain'.")
    rebuilt = create_terrain_object(
        config=TerrainConfig(),
        textures=TerrainTexturePaths.from_directory(PROJECT_ROOT / "assets"),
        name="__Parity_Rebuilt__",
    )
    bpy.context.view_layer.update()
    source_coords = evaluated_coordinates(source)
    rebuilt_coords = evaluated_coordinates(rebuilt)
    if len(source_coords) != len(rebuilt_coords):
        raise SystemExit(f"Vertex-count mismatch: {len(source_coords)} != {len(rebuilt_coords)}")
    maximum = 0.0
    nonzero = 0
    worst = None
    for index, (left, right) in enumerate(zip(source_coords, rebuilt_coords)):
        error = max(abs(a - b) for a, b in zip(left, right))
        if error:
            nonzero += 1
        if error > maximum:
            maximum = error
            worst = (index, left, right)
    print(f"vertices={len(source_coords)} nonzero_vertices={nonzero} max_abs_coordinate_error={maximum:.9g}")
    print(f"worst={worst}")


if __name__ == "__main__":
    main()
