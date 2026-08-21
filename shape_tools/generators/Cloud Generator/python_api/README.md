# Rebuilt Cloud Generator API

`cloud_generator.py` is a self-contained `bpy` reconstruction of the Geometry
Nodes cloud workflow in this repository.  It uses no data from the original
`.blend` once imported.

## Use in Blender

Put this repository on `sys.path`, then attach the system to any mesh:

```python
import bpy
from python_api.cloud_generator import CloudParameters, add_cloud_modifier

source_mesh = bpy.context.active_object
cloud_modifier = add_cloud_modifier(
    source_mesh,
    CloudParameters(
        density=3500.0,
        noise_displacement_scale=0.16,
        global_offset_strength=0.59,
    ),
)
```

The public functions are:

- `ensure_cloud_material()` — creates/reuses the white Principled Volume material.
- `build_cloud_node_group()` — builds/reuses the 20-node group without attaching it.
- `add_cloud_modifier(object, parameters)` — normal high-level entry point.
- `set_cloud_parameters(modifier, parameters)` — changes an attached rebuilt modifier.

The three effective parameters intentionally preserve the original graph's
coupling: `density` affects both point distribution and final volume density;
`noise_displacement_scale` affects both noise displacement stages; and
`global_offset_strength` controls the source's fixed Voronoi-derived position
offset.  The group also contains two clearly named legacy sockets, which remain
inactive because that is how the inspected source graph is wired.

## Validate without the source asset

This starts Blender with an empty factory scene, creates Suzanne, builds the
reconstructed system, and asserts the node/link count and input semantics:

```powershell
& 'C:\Program Files\Blender Foundation\Blender 5.0\blender.exe' `
  --background --factory-startup --python python_api\validate_cloud_generator.py
```

## Reusable reverse-engineering workflow

For another Blender asset, first create a complete, data-only snapshot:

```powershell
& 'C:\Program Files\Blender Foundation\Blender 5.0\blender.exe' `
  --background 'path\to\asset.blend' --python inspect_blend.py -- report.json
```

`inspect_blend.py` records objects, modifiers and their custom socket values,
all Geometry Node group interfaces/nodes/links, material node graphs, and image
dependencies.  Reconstruct each discovered data-block using `bpy.data.*.new`,
then wire nodes by named socket.  Make the public Python API use interface
socket identifiers rather than generated `Socket_#` names, as this module does.
Finally, create a factory-startup validation script that asserts topology and
exercises the graph without reading the original file.

For the concrete graph analysis, constants, and known fidelity limits, see
`../WORKFLOW_ANALYSIS.md`.
