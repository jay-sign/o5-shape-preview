# Recovered terrain workflow

## What the source contains

The `.blend` is a Blender 5.0.1 scene with one mesh object, `terrain`, two Sun
lights, one packed-HDR World, one Geometry Nodes modifier, and one material.
There are no linked libraries, text scripts, cache files, volumes, simulations,
or external geometry dependencies. The original base mesh is an 8-vertex cube,
but the Geometry Nodes graph does not consume it: it generates a grid from
scratch.

The active modifier calls a wrapper group, `Geometry Nodes Terrain`, which only
passes its literal control values to the actual group, `NodeGroup`. The latter
is the terrain system. Its material root only calls `NodeGroup.001`; that is the
layered terrain shader. The full structural source-of-truth dump is
[`blend_audit.json`](blend_audit.json).

## Effective source parameters

| Geometry control | Effective value |
| --- | ---: |
| Seed | 11 |
| Vertices X / Y | 512 / 512 |
| Subdivision | 0 |
| Size X / Y | 4 / 4 |
| Scale / Detail | 0.68 / 15 |
| Terrain / Ground Level | 0.40 / 0.16 |
| Crater-Peaks / Mt Height | 1.0 / 0.0 |
| Rocky Surface / Terraces | 0.0 / 0.0 |

| Material control | Effective value |
| --- | ---: |
| Rock Strength | 0.09 |
| Rock / Grass Scale | 25 / 5 |
| Grass Covered | 0 |
| Rock Color | `(1, .4207129, .2090924, 1)` |
| Grass Color | `(.7596704, .9430020, .2465709, 1)` |

## Geometry logic

```mermaid
flowchart LR
    P["Controls"] --> G["Grid: Size and Vertex Count"]
    G --> S["Optional Subdivide"] --> D["Set Position Z"] --> SM["Smooth"] --> M["Set Material"]
    P --> C["Position blended with multifractal noise"]
    C --> N["4D fBM noise: Seed, Scale, Detail"]
    N --> H["Screen mix with secondary noise minus Mt Height"]
    H --> R1["Lowland ramp"]
    H --> R2["Midland ramp"]
    H --> R3["Peak ramp"]
    R1 --> L["Ground -> Terrain Level"]
    L --> I["Midland height blend"]
    R2 --> I
    I --> K["Peak blend"]
    R3 --> K
    K --> T["RGB Curve terrace profile"] --> D
```

`Rocky Surface` is not a surface shader setting. It is the small (0–0.1)
factor which blends the world position with a 3D multifractal noise field before
the primary 4D terrain noise. `Terraces` is the factor of the final RGB Curve;
zero leaves its height input unchanged and one applies the full hand-drawn
terrace profile. The secondary noise node intentionally has no vector input,
matching the source.

## Material logic and dependencies

The shader uses generated coordinates, independently scaled for rock and grass.
Rock displacement, albedo, and roughness maps feed a rock Principled BSDF and a
material displacement output. Grass albedo, roughness, and normal maps feed a
second Principled BSDF. A normal-Z slope ramp plus `Grass Covered` drives the
Rock/Grass Mix Shader. The material reads these exported packed assets:

- `rock_face_03_disp_4k.png`, `rock_face_03_diff.png`,
  `rock_face_03_rough.png`
- `grass_03_Albedo.jpg`, `grass_03_Roughness.jpg`, `grass_03_Normal.jpg`
- `forest.exr` for the World environment

The source also contained an unassigned rock-normal Image Texture and Normal
Map with no link to a visible output, plus four layout-only Frame nodes. Those
have no effect and are intentionally not recreated.

## Verification

On Blender 5.0.1 the source evaluates to 262,144 vertices, 523,264 edges, and
261,121 polygons with a bounding box of `(-2, -2, 0.33793694)` to
`(2, 2, 0.91212428)`. The standalone implementation produces the same counts
and bounds to less than `1.8e-7` Blender units per coordinate. The parity test
in [`tools/validate_geometry_parity.py`](tools/validate_geometry_parity.py)
builds a fresh API terrain in memory next to the source and compares every
vertex.

## What cannot be reproduced bit-for-bit

Opening the supplied source emits Blender's repair warning for an invalid node
link (`Group Input:Socket_2 -> Clamp:Value`). Blender repairs it to the intended
`Subdivision` control before evaluation. A newly-created node tree has fresh
node/socket identity and small floating-point evaluation differences: 102,513
of 262,144 vertices differ, with a maximum absolute coordinate delta of
`1.78813934e-7`. Therefore the recreation is geometrically equivalent at normal
rendering precision, but cannot honestly be claimed bit-identical.

The exact original packed file bytes are not recoverable through normal `bpy`
image APIs; `assets/` is an export of decoded image data. The maps, their
dimensions, and their color-space assignments are preserved for practical
visual equivalence, but JPEG/EXR export encoding can prevent byte identity.
Blender versions, render engine settings, color management, and GPU driver
behavior can introduce additional visual differences. There is no source camera
to reproduce.
