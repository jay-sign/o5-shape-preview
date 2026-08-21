# Albero: recovered bpy workflow

This folder recreates the Geometry Nodes workflow in `../blender/Albero v.03.1.blend` without linking or opening that file at runtime.  It was tested with Blender 5.0.1.

## What was recovered

The live object is `BezierCurve`, whose `GeometryNodes` modifier points to the small `Tree_01` wrapper.  The wrapper does not use the carrier object's geometry: it creates a vertical `Curve Line` from `(0, 0, 0)` to `(0, 0, 17.3)` and passes it into the master group, `Albero`.

`Albero` has 308 nodes and 413 links.  Its dependency closure is 10 Geometry Nodes groups / 467 nodes / 626 links:

| Group | Role |
| --- | --- |
| `Albero` | Master: combines trunk, branches, twigs, leaves/needles, materials, UV, and wind |
| `curve or curves` | Chooses a spline/curve by its exposed curve index |
| `Trunk noise` | Resamples the trunk curve and offsets it with Noise Texture fields |
| `Branch Noise` | Applies resampling, curve handles, and noise to branch splines |
| `Twigs noise` | Equivalent curve shaping/noise stage for twigs |
| `Rotation` | Branch orientation from curve tangent, random value, and radial distribution |
| `Rotation twigs` | Twig/leaf orientation field |
| `instancing` | Geometry instancing and realization helper |
| `Wind` | Time-varying branch/trunk vector field |
| `Wind Leaves` | Time-varying leaf-card vector field |

The master graph works as follows:

1. It selects the requested incoming curve, resamples/trims it, gives it a radius profile, then applies trunk noise.  A curve circle profile plus **Curve to Mesh** produces the trunk, and the selected trunk material is assigned.
2. It distributes branch start points across the trunk (bounded by start/end positions and probability), builds/reshapes branch curves, applies noise and tangent/radial rotation, then converts them to mesh with an independently controlled radius taper.
3. It repeats this pattern for twigs, using the branch length ratio and separate twig count, angle, radius, shape, resampling, and noise controls.
4. Leaves and optional needles are generated as grid/card instances, oriented and randomized on the twig network.  Separate material, amount, scale, radial-distribution, volumize, and range controls drive these two paths.
5. The final geometry joins the trunk, branches, twigs, leaves, and needles.  Wind groups use scene frame/time and 4D Noise Texture to offset the mesh; the master switch controls whether wind is applied.

The exact machine-readable node inventory, socket defaults, scalar node properties, links, nested group references, and the eleven source wrapper presets are in `albero_workflow.json`.  That is the authoritative full graph description; it is deliberately data rather than 500 lines of hand-written `nodes.new()` calls.

## Use it in a blank Blender file

```python
import sys
sys.path.insert(0, r"C:\path\to\Test\python_api")

from albero_api import create_tree

tree = create_tree(
    height=17.3,
    preset="Tree_01",  # the source object's saved setup
    parameters={
        "branch_count": 37,
        "branch_length": 16.4,
        "twig_count": 13,
        "leaf_count": 97,
        "wind_enabled": True,
    },
)
tree.set(trunk_radius_bottom=6.0, leaf_count=150)
```

`create_tree()` returns an `AlberoTree` containing the carrier object, Geometry Nodes modifier, private wrapper group, and master group.  The source `.blend` is never consulted during this call.

`available_parameters()` returns every exposed master interface socket with its source identifier, label, default, min/max range, and readable alias.  `PARAMETER_ALIASES` covers the non-section controls, including the full trunk, branch, twig, leaf, needle, and wind parameter surfaces.  Any original source socket ID (such as `Input_14`) can also be passed when an alias is not appropriate.

## Repeating the process for another project

Use the generic, read-only exporter first:

```powershell
& 'C:\Program Files\Blender Foundation\Blender 5.0\blender.exe' -b source.blend `
  --python export_gn_workflow.py -- 'Master Group Name' workflow.json
```

It serializes a root Geometry Nodes group plus all nested Geometry Nodes groups, their interfaces, links, node constants, group references, curve mappings, and Capture Attribute dynamic sockets.  `build_node_system(spec_path="workflow.json")` is the generic rehydrator.  A project-specific module should then provide friendly parameter aliases and a small wrapper suited to that system's inputs, just as `albero_api.py` does for Albero.

## Validation

`measure_source.py` and `test_rebuild.py` are read-only/evaluation checks.  At the source Tree_01 configuration, both produced exactly **13,131 vertices, 24,768 edges, and 11,969 faces**.  The rebuilt bounding box differed by at most about 0.017 Blender units; Geometry Nodes random/noise evaluation includes internal node identity details that Blender does not expose as stable Python state, so bit-identical positions cannot be promised across independently created node trees.  The same Blender version, parameters, and frame should keep the output extremely close.

## Deliberately separate dependencies

Geometry is fully reconstructed.  The source's saved wrapper injects `Wood_2` into **Material Trunk** and `LeafSet024 - 3x3.001` into **Material Leaves**.  Those shader graphs rely on packed Bark012 and LeafSet024 texture images from the original file.  They are not included in this standalone geometry export, so `create_tree()` makes simple fallback bark/leaf materials unless application-owned materials are passed via `bark_material=` and `leaf_material=`.  This preserves the complete geometry behavior but not pixel-identical PBR shading; supplying recreated/extracted versions of those two materials restores that visual dependency.
