"""Build a portable terrain scene from the reconstructed Python API.

Example:
    blender --factory-startup --background --python tools/build_standalone_terrain.py -- reconstructed_terrain.blend
"""

from __future__ import annotations

import sys
from pathlib import Path

import bpy

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT / "python"))

from terrain_generator import (  # noqa: E402
    TerrainConfig,
    TerrainTexturePaths,
    add_source_style_suns,
    create_environment_world,
    create_terrain_object,
)


def main() -> None:
    output = (
        Path(sys.argv[sys.argv.index("--") + 1]).resolve()
        if "--" in sys.argv
        else PROJECT_ROOT / "reconstructed_terrain.blend"
    )
    textures = TerrainTexturePaths.from_directory(PROJECT_ROOT / "assets")
    terrain = create_terrain_object(
        config=TerrainConfig(),
        textures=textures,
        name="Terrain",
        replace=True,
    )
    scene = bpy.context.scene
    scene.render.engine = "BLENDER_EEVEE"
    scene.world = create_environment_world(textures.environment_hdr, replace=True)
    add_source_style_suns()
    bpy.context.view_layer.objects.active = terrain
    terrain.select_set(True)
    bpy.ops.wm.save_as_mainfile(filepath=str(output))
    print(f"Built standalone terrain scene at {output}")


if __name__ == "__main__":
    main()
