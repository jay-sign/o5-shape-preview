# Cloud Generator asset: reverse-engineering report

Source inspected: `blender/cloud_generator/assets/Clouds .blend` with Blender
5.0.1.  The raw, machine-readable extraction is in `clouds_blend_report.json`;
run `inspect_blend.py` against any `.blend` to produce the same kind of report.

## What the asset contains

The asset has one relevant object, **Suzanne**, with a Geometry Nodes modifier
referencing **Clouds G**.  The modifier and node group are the complete effect:
there are no collections, referenced node groups, image textures, simulations,
or external files involved.  `Dots Stroke` is present as an unrelated material
and is unused.  The sole required output material is **Cloud**, a white
Principled Volume with Density `2.0` connected to Material Output's Volume
input.

`Clouds G` contains **20 nodes and 25 links**.  It takes input geometry and
returns **volume geometry**, not the intermediate mesh.

## Source modifier interface and actual wiring

| Source socket | Default | Actual consumers | Result |
|---|---:|---|---|
| `Socket_2` / Density | 3500 | Distribute Points in Volume; final Mesh to Volume Density | One control couples point count and final volume density. |
| `Socket_3` / Scale | 0.16 | Both Vector Math SCALE nodes | One control couples both noise displacement stages. |
| `Socket_4` / Density | 1.0 | none | Inactive legacy UI field. |
| `Socket_5` / Scale | 0.3 | none | Inactive legacy UI field. |
| `Socket_6` / Value | 0.59 | Math multiplier before the second point offset | Global point translation strength, despite the add-on's “V Density” label. |
| `Socket_7` / Material | Cloud | Set Material | Material on the final volume. |

The supplied add-on UI presents Socket 4 and Socket 5 as “Density 2” and
“Scale 2”, but the graph has no outgoing links from either.  They cannot affect
the result.  The rebuilt API keeps them visible only as explicitly inactive
compatibility sockets and exposes the three meaningful numerical controls.

## Reconstructed logic

```mermaid
flowchart LR
    A[Input mesh] --> B[Mesh to Volume<br/>voxel 0.1]
    B --> C[Distribute points in volume<br/>density + fixed seed 101]
    C --> D[Set Position<br/>Noise Color × shared Scale]
    D --> E[Set Position<br/>Position × constant Voronoi Color × -Value]
    E --> F[Points to Volume<br/>radius 0.2, voxel 0.1]
    F --> G[Volume to Mesh<br/>threshold 0.1]
    G --> H[Set Position<br/>Noise Color × shared Scale]
    H --> I[Mesh to Volume<br/>density + shared voxel 0.1]
    I --> J[Set Material] --> K[Output volume]
```

More literally, the first 3D Noise Texture is `Scale 2.8`, `Detail 2.0`,
`Roughness 0.5`, `Lacunarity 2.0`, `Distortion 0.34`; the second is `Scale
2.3`, `Detail 3.9`, `Roughness 0.5`, `Lacunarity 6.0`, `Distortion 0.0`.
Both use Color rather than Factor and `normalize = False`.

The middle Voronoi Texture is 3D F1, Euclidean, Scale `1.2`, Randomness `1.0`.
Its **Vector input is deliberately not connected**, so it evaluates at its
default `(0, 0, 0)` and produces a constant colour.  That colour is multiplied
by `-1`, then by `Value`, then used to scale Position.  Consequently this stage
is a global translation proportional to position, not a spatial Voronoi
deformation.  This perhaps unintended detail is preserved exactly in the
rebuilt graph.

## Standalone API

`python_api/cloud_generator.py` recreates the material and all nodes/links
directly through `bpy`; it never opens, appends, links, or references the
source `.blend`.  Its high-level use is:

```python
from python_api.cloud_generator import CloudParameters, add_cloud_modifier

modifier = add_cloud_modifier(
    bpy.context.active_object,
    CloudParameters(
        density=3500.0,
        noise_displacement_scale=0.16,
        global_offset_strength=0.59,
    ),
)
```

See `python_api/README.md` for command-line usage and the reusable inspection
workflow.

## Fidelity and limits

The generated group has the same 20-node/25-link topology, node constants,
and functional connections as the source, with clearer interface labels.
Blender's Geometry Nodes implementations are version-sensitive: point
distribution, OpenVDB voxelisation, volume-to-mesh conversion, and procedural
noise can change slightly between Blender releases or platforms.  Therefore
the module is designed to run on Blender 4.2+ and was validated on 5.0.1; its
output should be exact in the same engine/version and visually very close
otherwise.  The source has no baked volume or simulation cache to extract.
