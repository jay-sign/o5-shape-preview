# Standalone Terrain Generator Reconstruction

This directory contains a source-independent recreation of
`blender/Terrain Generator/Terrain Generator GeoNodes.blend`.

The reusable API is [python/terrain_generator.py](python/terrain_generator.py).
It creates new Geometry Nodes and shader datablocks with `bpy`; it does not
append, link, or otherwise read the source blend at runtime.

## Build a portable scene

The source had its HDR and PBR maps packed.  They have been exported to
[`assets/`](assets/) so the rebuilt material no longer needs the source blend.

```powershell
& 'C:\Program Files\Blender Foundation\Blender 5.0\blender.exe' --factory-startup --background --python tools\build_standalone_terrain.py -- reconstructed_terrain.blend
```

The resulting [reconstructed_terrain.blend](reconstructed_terrain.blend)
contains newly-created geometry nodes, material nodes, world, and preview Sun
lights. Its only external asset paths point at `assets/`.

## Use from your own bpy script

```python
from pathlib import Path
from terrain_generator import TerrainConfig, TerrainTexturePaths, create_terrain_object

textures = TerrainTexturePaths.from_directory(Path("/project/assets"))
terrain = create_terrain_object(
    TerrainConfig(seed=47, vertices_x=256, vertices_y=256, size_x=12, size_y=12),
    textures,
    name="My Terrain",
)
```

`TerrainConfig` exposes the original Geometry Nodes controls. `TerrainMaterialConfig`
does the same for the shader's rock/grass controls. Validation catches values
outside the ranges encoded by the source group. To change a live generator,
pass its Geometry Nodes modifier to `apply_terrain_config`.

## Inspect another project

The reusable inspection helpers are independent of this terrain:

```powershell
# structural audit: objects, modifiers, groups, sockets, links, materials, images
blender --background other.blend --python tools\audit_blend.py -- other_audit.json

# detailed node properties, color ramps, curve points, and effective socket links
blender --background other.blend --python tools\inspect_terrain_workflow.py

# export packed image dependencies so a reconstruction need not use other.blend
blender --background other.blend --python tools\extract_packed_images.py -- extracted_assets
```

`audit_blend.py` is generic despite the historical filename of the human-facing
inspector; use its JSON as the source of truth for a new reconstruction. Node
groups with simulations, scripts, external caches, or linked libraries need
additional domain-specific handling because their state may not be fully
described by node sockets alone.

See [WORKFLOW_REPORT.md](WORKFLOW_REPORT.md) for the recovered graph and the
reproducibility boundary.
