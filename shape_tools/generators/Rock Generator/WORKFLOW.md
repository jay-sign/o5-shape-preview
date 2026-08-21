# How the Rock_GN workflow actually works

Reverse-engineered from `blender/Rock_GN.blend` (written by Blender 4.4.32,
read here with 5.0.1). Everything below was read off the live datablocks — the
raw dumps are in `reports/02_rock_gn.txt`, `03_storeposition.txt` and
`04_distribute.txt`.

The file contains **two** procedural systems that share one material:

| System | Node group | Nodes | Drives |
|---|---|---|---|
| Single rock | `Rock_GN` | 61 | object `Rock_GN` (an 8-vertex cube) |
| Rock field | `Distribute Rocks` | 76 | object `Plane` (1837 sculpted verts) |
| Helper | `StorePosition` | 8 | called by both |
| Rock shader | `RockGen` | 140 | reads the attributes the GN trees write |
| Ground shader | `Material.001` | 94 | wraps groups `Dirt` / `RockyDirt` |

The interesting insight is that **the rock is never modelled — it is carved.**
A cube is inflated into a smooth blob, then that blob is *shrink-wrapped onto a
cloud of overlapping ico-spheres*. The spheres are the chisel. Everything that
reads as a chipped stone face is the negative space between them.

---

## 1. `Rock_GN` — the single rock

### Exposed parameters

| Socket | Type | Default | Object override |
|---|---|---|---|
| `Seed` | Int | 0 | 6 |
| `Cut Instance Distance Min` | Float (distance) | 1.1 | 1.3 |
| `Cut Instance Subdivisions` | Int 1–7 | 1 | 1 |
| `Cut Instance Radius` | Float (distance) | 2.6 | 2.72 |
| `Slice Strength` | Float | 2.0 | 2.0 |
| `Slice Scale` | Vector | (0.5, 0.5, 1.5) | same |
| `Voronoi Scale` | Vector | (0.5, 0.5, 1.0) | same |
| `Material` | Material | `RockGen` | same |

### Stage A — everything is scaled by the bounding box

Before anything else the tree derives its own unit of length:

```
d = distance(BoundingBox.Min, BoundingBox.Max)   # diagonal of the input
s = d * 0.3                                      # the intrinsic scale unit
```

Both cut parameters are multiplied by `s`:

```
ico_radius   = s * Cut Instance Radius
poisson_dist = s * Cut Instance Distance Min
```

This is why the generator is resolution-independent with respect to input size:
feed it a 2 m cube or a 200 m cube and you get the same rock, scaled. It is also
why `size=` on `rockgen.rock()` rescales the whole result instead of adding
detail.

### Stage B — the chisel (frame "Cut")

```
input cube ──> Subdivision Surface (level 5) ─────────────┐  the blob
     │                                                     │  8 -> 6146 verts
     └──> Distribute Points on Faces (Poisson,             │
              distance_min = poisson_dist, seed = Seed)    │
                    │                                      │
                    └──> Instance on Points                │
                             instance = Ico Sphere         │
                                 radius = ico_radius       │
                                 subdiv = Cut Instance Subdivisions
                             │                             │
                          Realize Instances                │
                             │  the "cutter cloud"         │
                             ▼                             ▼
              Sample Nearest Surface (FLOAT_VECTOR, value = Position)
                             │   for each blob vertex: the nearest point
                             │   on the surface of the cutter cloud
                          Blur Attribute (5 iterations)
                             │
                          Set Position  ◄── replaces position outright
```

`Sample Nearest Surface` + `Set Position` is a **projection**: every vertex of
the smooth blob is moved onto the skin of the sphere cloud. Where two spheres
overlap, the nearest-surface field has a crease, and the projected blob picks up
a concave scallop. That crease pattern *is* the rock's silhouette.

The 5-iteration `Blur Attribute` is what keeps it from looking like a bag of
marbles — it smears the projected positions across neighbouring vertices, so the
creases soften into worn edges.

> **Dead node:** a `Map Range` normalising Position into the bounding box to
> 0–1 is fully wired on its inputs but its output goes nowhere. It costs nothing
> and is reproduced for fidelity, but it does not affect the result.

### Stage C — re-smooth

`Subdivision Surface` level 1: 6146 → **24 578 vertices**, which is the final
count. Cheap, and it gives the slice stage enough vertices to cut into.

### Stage D — the slices (frame "Voronoi")

Two Voronoi textures, where **the first one warps the input of the second**:

```
p = Position

Voronoi #1   4D, feature = F1, scale 0.5, randomness 1
             Vector = p * Slice Scale
             W      = RandomValue(int 0..1000, seed = Seed)
             │
          Blur Attribute (2 it) ──> Separate XYZ ──> X
             │
warp = p + Normal * X            # domain warp along the surface normal

Voronoi #2   4D, feature = DISTANCE_TO_EDGE, scale 0.3,
             roughness 1, randomness 0.5
             Vector = warp * Voronoi Scale
             W      = RandomValue(int 0..1000, seed = Seed + 1)
             │
          Float Curve  (0,0) (0.322,0.121) (0.502,0.504 vector) (1,1)
             │
          × Slice Strength
             │
          Set Position, Offset = Normal * that
```

`DISTANCE_TO_EDGE` is the key choice. Distance to the nearest cell *boundary* is
a piecewise-linear field, so displacing along the normal by it produces **flat
planes meeting at sharp ridges** — the fractured, chipped look. An `F1` Voronoi
would have given rounded blobs instead.

The Float Curve pulls the low end down (0.32 → 0.12) and puts a `VECTOR`-handle
kink at the midpoint, which flattens the facet interiors and tightens the ridges.

The domain warp from Voronoi #1 is what stops the cells looking mechanically
uniform.

### Stage E — attributes for the shader

The tree hands three things to the material via named attributes:

| Attribute | Type / domain | Contents |
|---|---|---|
| `Masks` | FLOAT_COLOR, POINT | **R** per-island random (`seed = Seed + 2`)<br>**G** `Edge Angle` blurred 2× — a curvature/sharpness mask<br>**B** the Float Curve slice value from stage D |
| `Rock` | BOOLEAN, POINT | constant `True` — lets the shared material tell rock from ground |
| `rest_position` | FLOAT_VECTOR, CORNER | position before... nothing, actually (see below) |

`RockGen` reads `Masks` through a `Separate Color`, and the three channels are
consumed separately: **R** offsets a texture coordinate (`Combine XYZ.Z`) and
drives a `Map Range` + `Mix` factor, so it decorrelates the shading per rock;
**G** feeds the maths chain via `Math.015`; **B** feeds a further reroute chain.
The net effect is shading that tracks the carved geometry rather than floating
over it.

The seed fans out through a small adder chain, so one integer decorrelates three
consumers:

```
Seed     ──> Voronoi #1 W
Seed + 1 ──> Voronoi #2 W
Seed + 2 ──> Masks.R
```

### `StorePosition` (helper, 8 nodes)

Stores either `Position` or `UVMap × (X, Y, 1)` into a named FLOAT_VECTOR
attribute on the **CORNER** domain, selected by a `Switch to UV` boolean.
`Rock_GN` calls it with `Name='rest_position'`, `Switch to UV=False`, so it
stores plain position — giving the shader a deformation-independent coordinate
space to texture in.

> **Caveat worth knowing:** it is called *after* the final `Set Position`, so
> `rest_position` holds the *displaced* position, not a genuine rest pose. Any
> shader treating it as pre-deformation coordinates is being misled. This is
> faithfully reproduced because it is what the file does.

### A real quirk: `Island Count`, not `Island Index`

All three `Random Value` nodes take their **ID** from `Mesh Island` →
**`Island Count`**, which is a single number for the whole mesh (1 for a
connected cube), not a per-element index. So the "per-island" randomisation
collapses to one value: **`Seed` varies the rock as a whole, and nothing varies
within it.** Swapping in `Island Index` would make a multi-island input produce
genuinely different rocks per island. Almost certainly a wiring slip in the
original, preserved here for fidelity.

---

## 2. `Distribute Rocks` — the rock field

Exposes **only** `Geometry`. Every knob is an interior node value, which is why
`ScatterParams` addresses them by node name and socket index and reports
failures instead of assuming success.

```
ground ──> Set Position (Normal × (Noise(scale 0.1) − 0.5) × 2)   # rolling relief
      │
      ├──> Named Attribute 'Group' ──> [MUTED ×] ──> Density Factor
      │         hand-painted vertex weights
      │
      └──> Distribute Points on Faces (Poisson, dist_min 3, density 10, seed 23)
                │
                ├── Random Value ×7, all keyed on Island Index
                │      rotation: tilt ±0.524 rad (X/Y), spin ±6.283 rad (Z)
                │      scale:    (0.5,0.5,0.5) .. (1,1,1.5)
                │
                └──> Instance on Points
                         instance = ▼

           REPEAT ZONE, 32 iterations, Seed advancing 0,1,2...31
              Cube (1×1×1) ──> Group 'Rock_GN' (Seed = iteration)
                                   Cut Distance Min 1.25, Radius 2.75
                            ──> Geometry To Instance ──> Join Geometry
              = a library of 32 distinct rocks, built once
```

Also inside: `Geometry Proximity` ×2 and a `Delete Geometry` gated by a
`Random Value` BOOLEAN at probability 0.75 (seed −2), which thins the field;
`Sample Nearest Surface` to align instances to the ground normal; and
`Set Shade Smooth`.

**Output is instances, not a mesh.** `to_mesh()` cannot see Geometry Nodes
instances, so a naive read returns empty. `rockgen.measure()` detects this and
inserts a temporary Realize Instances pass.

### Viewport and render deliberately differ

```
Is Viewport ──> Switch (int: False→1, True→0) ──> Clamp(0..11) ──> Subdiv Level
```

Viewport gets level **0**, render gets level **1**. This is intentional
authoring, not a bug — but it means *the rock field is not the same geometry in
the viewport as at render time.* Measurements must state which mode they used;
the recorded ground truth is viewport mode.

### `Density Factor` is not a settable number

`Density Factor` is driven by `Math.007`, a **muted** MULTIPLY. A muted node
passes its first input straight through, so the socket carries the raw
hand-painted `Group` weight, and the `Color Ramp`-of-noise wired into its second
input is entirely bypassed. Any literal written to that socket is ignored by
Blender.

`ScatterParams` therefore has no `point_density_factor` field — it would have
been a knob that silently does nothing. To change scatter density spatially you
paint the vertex group. Unmuting `Math.007` would re-enable the noise mask.

---

## 3. How the parameters reach the geometry

```
RockParams ──> modifier inputs on Rock_GN  (9 sockets, safe to set)
ScatterParams ──> interior sockets of Distribute Rocks  (by node name + index,
                  verified on write, raises under strict=True)
```

Defaults in both classes are **the values the source objects actually carried**,
not the trees' own socket defaults. That is why calling `rockgen.rock()` with no
arguments reproduces the file rather than approximating it.

---

## 4. Verification

Two independent checks, both currently clean:

**Structural** — rebuild every spec into an empty file, diff node sets, node
types, every link by socket index, socket defaults, colour ramps, curve
mappings:

```
Compositing Nodetree [20]  OK      Dirt [89]             OK
Distribute Rocks [76]      OK      Rock_GN [61]          OK
RockyDirt [76]             OK      StorePosition [8]     OK
MATERIAL Material.001 [94] OK      MATERIAL RockGen [140] OK
TOTAL ISSUES: 0
```

**Behavioural** — evaluate through the depsgraph and compare against ground
truth measured from the .blend:

| Object | Verts | Polys | `pos_sha256` |
|---|---|---|---|
| `Rock_GN` | 24 578 | 24 576 | `3db76ddcc9dc5158` |
| `Plane` (realized) | 2 164 701 | 2 164 420 | `570aa27af4ab246e` |

Both hashes match the original file exactly. `pos_sha256` is order-sensitive, so
this is a stronger claim than "looks the same" — it means every vertex is in the
same place *and* in the same slot.

Getting there required reproducing the input cube's **vertex order, edge order
and face winding** exactly, not just its shape: Catmull–Clark subdivision derives
its output from input topology, and edge winding alone moved 434 of 24 578
output vertices.

See `LIMITS.md` for what does not transfer.
