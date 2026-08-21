# How the Stylized Tree Generator works

A read of the actual graph, node by node, written from the extracted data rather
than from the product page. Every number here was read out of
`stgtree/data/stg_ir.json.gz` and can be re-checked with `blendkit report`.

Source: `stylizedTreeGeneratorAssets_Rei.blend`, authored in Blender 4.2
(`bpy.data.version == (4, 2, 66)`), read here with Blender 5.0.1.

## What is in the file

| | |
|---|---|
| node groups | 26 — 14 Geometry Nodes, 12 shader |
| nodes / links | 1221 / 1466 across all groups |
| the main graph | `Stylized Tree Generator GN`, 313 nodes, 371 links, 43 interface items |
| the bush graph | `Stylized Tree Block GN`, 151 nodes, 169 links, 20 interface items |
| materials | 31 |
| leaf textures | 12 × 1024² PNG |
| driven objects | 12 (11 presets + the canonical demo object) |
| baked object | 1 (`STG_presetTreeBlock.001`, modifier already applied) |

The main graph calls six subgroups: `Curve To Mesh UV` ×3, `Rotate Normals` ×3,
`Displace Curve` ×2, `Displace Curve XY`, `Remesh`, `Combine Simplified Islands`.
The author organised it into 25 frames, which are the real structure of the thing
and which the parameter sections follow.

## The pipeline

The graph is one long chain with three branches that rejoin at the end. In
evaluation order, with the frame each part lives in:

### 1. Trunk (`TRUNK`, 16 nodes)

`Curve Line` gives a vertical segment of length `trunk.height`.
`Resample Curve.001` cuts it into `trunk.resolution_height` points — these points
are simultaneously the trunk's own geometry *and* the candidate sites for main
branches, which is why one parameter controls both.

`Displace Curve XY` (a subgroup) pushes each point sideways with a Noise Texture.
Its Scale input is `trunk.disp_scale / trunk.height`, so the silhouette keeps its
character when the tree is scaled — and `disp_scale` is therefore not a wavelength
in metres.

`Width (Radius)` sets the radius along the curve; `Base Scale` (9 nodes) adds the
flare at the foot, controlled by `trunk.base_scale` and `trunk.base_position`.

### 2. Main branches (`MAIN BRANCHES`, 25 nodes)

`Density Random and Start From` decides which trunk points sprout:

- `Random Value.004`, a boolean with **probability 0.6**, culls 40% of candidates;
- `Curve Endpoint Selection` arithmetic removes the bottom `branches.start_from`
  fraction and the top 5%.

So the branch count is roughly `0.6 × branches.density × (0.95 − start_from)` —
about 8 at the default of 20, not 20. `branches.density` is a candidate count.

`Instance on Points` puts a branch curve on each surviving point. `Rotate` (9
nodes) aims it with `Align Euler to Vector` plus yaw/pitch jitter from
`Random Value` (±π) and `Random Value.001` (±0.3), offset by
`branches.angle_offset`. `Scale` applies `branches.length` and `branches.width`.
A second `Displace Curve` bends the result.

### 3. Secondary branches (`SECONDARY BRANCHES`, 24 nodes)

The same pattern one level down: `Resample Curve` over the branches produces
candidates, and `Random Value.005` — **probability 1.0** — culls nothing. Every
candidate above `secondary_branches.start_from` sprouts a twig, so this density
behaves far more literally than the main one. `Instance on Points.001` places
them; `Rotate`/`Scale` frames and a `Displace Curve` finish them.

### 4. Skinning

`Join Geometry.002` merges trunk, branches and twigs — still curves. Three
`Curve To Mesh UV` subgroup calls skin them with a circle profile of
`trunk.resolution_width` vertices and write a `UVMap` corner attribute
(`Store Named Attribute` / `.001`), so the bark texture has somewhere to live.

### 5. Canopy blocks (`LEAVES BLOCKS`, 18 nodes)

`Instance on Points.002` drops an icosphere — a "block" — on each branch tip,
sized by `leaves_blocks.size` / `.width` / `.resolution` and jittered 0.8–1.2 by
`Random Value.006` (**seed hardcoded to 0**). `Join Geometry.001` collects them and
the `Remesh` subgroup fuses them into a single hull via Mesh to Volume → Volume to
Mesh.

`Shadows` (8 nodes) is where `cast_shadows` lives, and it does not do what the name
suggests: a `Switch` picks the `noShadows` or `opaqueShadows` material, then
`Material Selection` finds the `noShadows` faces and `Delete Geometry` **removes
them**. `cast_shadows=False` deletes the hull copy outright. `Remove Artefacts`
(`Delete Geometry.002`) cleans up what the remesh left behind.

This hull is the quiet centre of the asset. It is the surface leaves are scattered
on, the source of the fake normals, and — optionally — a visible part of the tree.

### 6. Leaves (`LEAVES`, plus `Cover Leaves` 17 and `Outer Leaves` 18 nodes)

`Distribute Points on Faces` scatters points on the hull at `leaves.density` with
`leaves.seed`, in `RANDOM` mode (not Poisson). `Instance on Points.003` puts a leaf
card on each, scaled by `leaves.size`, then `Translate Instances` pushes each card
0.05–0.15 along its local Z (`Random Value.012`, **seed 0 again**) so the cards do
not lie exactly on the hull.

`Outer Leaves` repeats this on a hull pushed out by `leaves.outer_offset`, giving
the fuzzy silhouette. `Join Geometry.005` collects both sets.

### 7. Output and the fake normals (`NORMALS`, 5 nodes + 3 sub-frames)

`Switch.001` decides whether the hull itself joins the visible output, tagged
`leavesBlock = 1` (`Store Named Attribute.006`). `Join Geometry` merges bark and
leaves, `Realize Instances` flattens, and `Store Named Attribute.002` tags
everything `TreeLeavesGRP = 1.0`.

Then the trick that makes the asset look the way it does. Three vector attributes
are baked onto the points:

| attribute | sampled from |
|---|---|
| `LeavesNormals_GN` | the canopy hull |
| `LeavesNormalsSmooth_GN` | the hull with islands simplified (`Combine Simplified Islands`) |
| `LeavesNormalsSphere_GN` | a squashed UV sphere fitted to the bounding box (`Modified Sphere`) |

The leaf shaders read these *instead of* the real geometry normals, so a few
hundred flat cards light as one soft volume. Each is passed through
`Rotate Normals` so it is stored pre-rotated by the object's own rotation — which
is why rotating an object that has the generator **applied** needs the separate
`Object Rotation to Normals` modifier.

## The parameter interface

36 inputs on the tree graph, 16 on the bush graph, 10 on `Scatter STG`, 4 on
`Add Wind Leaves`. The tree parameters group as: 2 global, 9 trunk, 9 branches,
5 secondary branches, 5 leaves blocks, 5 leaves — the sections the frames imply.

The author had no panels available in 4.2, so sections are marked with **unnamed
String sockets whose default value is the heading** — `'TRUNK'`, `'BRANCHES'`, and
so on. That matters: nine parameter names collide (three separate sockets are
called `Density`), and those string markers are the only thing in the file that
disambiguates them. `stgtree.params` uses them to build the dotted names
`trunk.width` vs `branches.width`.

`random_generator` is a master seed that is added to each section's own seed — in
three places. In three others the Math node that computes the sum is **wired to
nothing**, so changing it alone leaves branch displacement, twig displacement and
the outer leaves exactly where they were. See `quirks.DANGLING_SEED_NODES`.

## The bush graph

`Stylized Tree Block GN` is steps 5–7 with no tree: it takes an icosphere, remeshes
it, scatters leaves on it and bakes the same three normal attributes. Both shipped
bushes use `Icosphere.001` as their base mesh. It calls `Rotate Normals` ×3 and
`Combine Simplified Islands`.

## The rest of the library

| group | what it does |
|---|---|
| `Curve To Mesh UV` | skin a curve and generate a sane UV layout |
| `Displace Curve`, `Displace Curve XY` | noise displacement of curve points |
| `Remesh`, `Remesh Res40` | Mesh to Volume → Volume to Mesh union |
| `Simplify Mesh Island`, `Combine Simplified Islands` | per-island simplification for the smooth normal source |
| `Smooth`, `Rotate Normals` | small utilities |
| `Wind`, `Add Wind Leaves` | animated wind, applied as a second modifier |
| `Object Rotation to Normals` | fixes the baked normals after the generator is applied |
| `Scatter STG` | a full 29-node scatterer that **no object in the file uses** |

Shaders: `Tree Leaves Shader 01` in Custom (108 nodes) and Simple (95) variants,
`Stylized Bark Texture`, `Stylized birch texture`, `Painterly Toon Shader`,
`Painterly Texture`, `Paint Strokes`, `Trunk Moss`, `Trunk Base Color`,
`Add Color Variations`, `Simple Toon Shader`.

## Reading this from Python

```python
from stgtree import quirks
print(quirks.report())          # every oddity above, with its consequence
```

```bash
python -m blendkit report out/stg.json --detail
```
