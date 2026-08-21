"""Smoke-test a non-default API configuration in an otherwise empty Blender."""

from __future__ import annotations

import sys
from pathlib import Path

import bpy

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT / "python"))

from terrain_generator import TerrainConfig, TerrainTexturePaths, create_terrain_object  # noqa: E402


def main() -> None:
    config = TerrainConfig(
        seed=47,
        vertices_x=17,
        vertices_y=13,
        size_x=6.0,
        size_y=2.0,
        scale=0.83,
        terrain_level=0.55,
        ground_level=0.08,
        crater_peaks=1.2,
        mountain_height=0.1,
        rocky_surface=0.05,
        terraces=0.75,
    )
    object_ = create_terrain_object(
        config,
        TerrainTexturePaths.from_directory(PROJECT_ROOT / "assets"),
        name="Parameterized Terrain",
    )
    depsgraph = bpy.context.evaluated_depsgraph_get()
    evaluated = object_.evaluated_get(depsgraph)
    mesh = evaluated.to_mesh()
    try:
        expected_vertices = config.vertices_x * config.vertices_y
        expected_polygons = (config.vertices_x - 1) * (config.vertices_y - 1)
        assert len(mesh.vertices) == expected_vertices
        assert len(mesh.polygons) == expected_polygons
        print(f"vertices={len(mesh.vertices)} polygons={len(mesh.polygons)}")
    finally:
        evaluated.to_mesh_clear()
    print("Parameterized terrain API smoke test passed.")


if __name__ == "__main__":
    main()
