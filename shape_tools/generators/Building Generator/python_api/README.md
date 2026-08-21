# Buildings Generator, reverse-engineered

`Buildings Generator.blend` is a Geometry Nodes building generator: 29 preset
buildings, each driven by a "building floor" number. This directory contains that
workflow rebuilt in Python, plus the general-purpose toolkit used to get it out of
the file — so the same procedure works on other `.blend` projects.

Nothing here reads the original `.blend` at runtime. The geometry, placements,
materials, and node graphs were extracted once and now live as Python data. The
facade textures are packed inside the source file, so recover them once and the
rebuilt buildings are fully textured:

```bash
python -m blendkit unpack "../buildings_generator/assets/Buildings Generator.blend" -o out/textures
python examples/01_quick_start.py
```

![seven rebuilt buildings, textured](out/examples/render.png)

Five presets and two generated footprints, rendered from the Python API alone —
no `.blend` involved. The two on the right are 3×2 and 2×2 bay towers, footprints
the original file cannot express.

```python
import bpy, buildings

obj = buildings.build("Building 5", floors=6, texture_dir="out/textures")
buildings.BuildingGenerator.set_floors(obj, 12)      # Floors is a live input

mesh = buildings.build("Building 5", floors=6, mesh=True)   # same thing, no modifier

from buildings import BuildingGenerator
tower = BuildingGenerator.box(width=4, depth=3, floors=20).build()   # off-preset
```

Leave `texture_dir` off and you still get complete, renderable materials — just
with neutral stand-ins instead of the photographs.

Everything must run under an interpreter that has `bpy`. In this checkout that is
`../../.venv/Scripts/python.exe`; plain `python` does not have it.

One scale note that surprises people: **one "floor" unit is one panel**, and the
panel textures are photographs that already depict 15–20 storeys of windows each.
So `floors=3` reads as a mid-rise, not a three-storey walk-up.

---

## 1. How the original workflow works

### The one-parameter story

Every one of the 29 buildings is the same graph shape with different constants
baked in. The only thing a user touches is a single integer labelled
**"building floor"** on the modifier — one unit is one storey.

```
                                          ┌─────────────────────────────┐
 "building floor" ──▶ Mesh Line ─────────▶│ points, one per storey      │
                      (OFFSET / TOTAL,    └──────────────┬──────────────┘
                       start 0,0,0                       │
                       offset 0,0,1)                     │
                                                         ▼
  Collection Info(fcN) ──▶ Instance on Points ──▶ Transform ──▶┐
  transform_space=ORIGINAL      ▲                (place wall)  │
                                │                              │
       Align Euler to Vector ───┘                              ├──▶ Join
       axis=X, vector=(0,0,1)                                   │   Geometry ──▶ Output
       pivot=AUTO, factor=1                                     │
            (× 6 wall branches per graph)                       │
                                                                │
  Cube ──▶ Store Named Attribute ──▶ Set Material ──▶ Transform ┘
           ('uv_map', FLOAT_VECTOR,                  ▲
            CORNER)                     Instance on Points
```

Reading it in order:

1. **`Mesh Line`** in `OFFSET` / `TOTAL` mode emits *N* points at
   `(0, 0, 0) + (0, 0, 1)·i`. `Count` is the parameter; the offset is a unit Z
   step, so **one storey = 1.0 Blender unit**.
2. **`Collection Info`** pulls in a facade-panel collection (`fc1` … `fc28`), one
   panel object per collection. `transform_space='ORIGINAL'` matters: it bakes the
   source object's *world* transform into the instance, so the panels' authored
   positions come along for the ride. This is the reason for step 4.
3. **`Instance on Points`** copies that panel onto every storey point, with its
   `Rotation` fed from **`Align Euler to Vector`** (`axis='X'`,
   `vector=(0, 0, 1)`, `pivot='AUTO'`, `factor=1`). The panels are modelled
   **lying flat in XY** — local +X is the storey direction — and this node stands
   them up by rotating local +X onto +Z. With `pivot='AUTO'` that is the minimal
   rotation: −90° about +Y, i.e. `(x, y, z) → (−z, y, x)`. A panel wound CCW in XY
   ends up with its normal along −X, which is why placement rotations are what
   they are (see below).
4. **`Transform`** moves the stack into place: an XY translation, a Z-only
   rotation, and `z = +4.9`. That 4.9 is not a design choice, it is a
   cancellation. Building 2's panel `f4` has world X range
   `[−4.604675, −3.602693]`; after alignment that becomes its Z range, and `+4.9`
   lifts it to `[0.295325, 1.297307]` — matching Building 2's measured floor at
   `z = 0.29532`. The panels were modelled a few metres off-origin and the graph
   subtracts it back out. Panel heights sit near the 1.0 storey step but not on it
   (`f2` is 0.99716, `f4` is 1.00198), so consecutive floors gap or overlap by a
   fraction of a millimetre depending on which panel a building uses.
5. **Six wall branches** are authored per graph, at Z rotations drawn from
   {0°, 90°, 270°}. Across all 174 branches the tally is exactly
   **0°: 116, 90°: 29, 270°: 29**.
6. **The slab branch** is a `Cube` (per-graph size, subdivision 2/2/2) →
   `Store Named Attribute` (`'uv_map'`, `FLOAT_VECTOR`, `CORNER`) →
   `Set Material` → `Transform` (components mode, per-graph translation and
   scale) → `Instance on Points`. It is the floor plate, and unlike the walls it
   has **no downstream Transform**.
7. **`Join Geometry`** merges everything and hands it to the group output — as
   *instances*, not realized geometry.

### Three structural variants

The 29 graphs are not identical. Grouped by what is actually wired into
`Join Geometry`:

| group | graphs | walls joined | walls left dangling | slab |
|---|---|---|---|---|
| A | 12 | 6 | 0 | one per storey |
| B | 1 (`b3`) | 4 | 2 | one per storey |
| C | 16 | 4 | 2 | pinned to **1** point |

Group C is the interesting one: its slab `Instance on Points` is fed a
*separate* one-point line, so those buildings get a single ground slab rather than
a plate per floor. Groups A and B stack a plate on every storey. And in 17 of 29
graphs, two wall branches are fully built but never connected — leftovers from
authoring, invisible in the output.

### Quirks worth knowing

- **The object's own mesh is ignored.** No graph contains a `Group Input` node
  feeding geometry, so the default 8-vertex cube on each object contributes
  nothing. The graph is a pure generator.
- **Object → graph mapping is not the identity.** `Building 1`–`Building 23` use
  `b1`–`b23`, but `Building 24`–`Building 29` use `b25`–`b30`. **There is no
  `b24`.**
- **`fc22` is never referenced.** The collection and its panel `f22` exist but no
  graph pulls them in.
- **The `uv_map` attribute is dead.** No material contains a
  `ShaderNodeAttribute` or `ShaderNodeUVMap` node, so nothing reads it. It would
  not work anyway: stored as `FLOAT_VECTOR` on `CORNER`, it is not a real UV
  layer.
- **Two orphan shader node groups.** `Blur` (6 nodes) and `White Balance` (12
  nodes) are in the file but no material instantiates either.
- **Materials are 29 copies of one template**: `Texture Coordinate`.UV →
  `Mapping` → `Image Texture` → (`Hue/Saturation`) → `Principled BSDF`, with
  normal maps via `Normal Map`. 113 packed images back them.
- **The evaluated result carries an unused empty material slot.** The `Cube` node
  emits geometry with no material and `Set Material` then appends one, so the
  realized mesh gets a `None` slot *ahead* of the slab's material. Zero polygons
  point at it, but it shifts every later slot index — e.g. Building 5 realizes as
  `['w4', None, 'w3']`. Reproduced faithfully by default.

---

## 2. What is in here

Two layers, deliberately separate.

| | |
|---|---|
| **`blendkit/`** | Generic. Knows nothing about buildings. Extract any `.blend` to JSON, report it, replay it, or compile it to a standalone script. |
| **`buildings/`** | Specific. The buildings workflow as a clean parametric API, with the recovered data as Python. |

```
blendkit/            general reverse-engineering toolkit      (2 234 lines)
  ir.py              .blend  -> JSON IR   (RNA introspection, version-tolerant)
  report.py          IR      -> readable indented pseudo-code
  rebuild.py         IR      -> live datablocks
  codegen.py         IR      -> standalone Python source
  cli.py             extract / report / codegen / rebuild / verify
buildings/           the workflow, rewritten                  (2 609 lines)
  presets.py         29 recovered presets: wall + slab placements
  facades.py         28 captured panel meshes + `quad()` generator
  material_specs.py  29 material specs (texture roles, mapping, factors)
  materials.py       spec -> live Principled BSDF material
  generator.py       BuildingGenerator: builds Geometry Nodes graphs
  direct.py          the same geometry evaluated in Python via bmesh
  data/              buildings_ir.json (3.5 MB) — the faithful capture
examples/            01 quick start · 02 all presets ·
                     03 beyond the presets · 04 the generic recipe
```

### `buildings` — the clean rewrite

Two backends produce the same geometry:

- **`generator.py`** builds a real Geometry Nodes graph, so the result stays
  procedural and editable in Blender.
- **`direct.py`** evaluates the same maths in Python and writes a mesh with
  `bmesh` — no modifier, no depsgraph. Useful for exporters and headless batch
  work, and it doubles as an independent check on the graph path.

Per wall panel copy *k*, both compute:

```
v_world = Rz(placement.rotation_z) @ (R_align @ v_panel + (0, 0, k·h)) + placement.xyz
```

Two intentional departures from the original:

1. **`Floors` is a real group input** (Int, min 1, max 512) instead of a
   hard-coded `Mesh Line` count. `set_floors()` / `get_floors()` work on either,
   so the same helpers drive original and rebuilt objects.
2. **One graph, N objects.** The original needs 29 near-duplicate graphs because
   its footprints are hard-coded. Here the footprint is data, so
   `BuildingGenerator.box(width, depth, floors)` generates any rectangular
   footprint at any bay size, and hand-authored `WallPlacement` lists cover the
   rest (see the L-shaped tower in example 03).

`Panel.normalized()` folds a captured panel's baked-in offset back in and
re-zeroes it, so it builds correctly with `base_z=0` instead of relying on the
`+4.9` pairing.

### `blendkit` — the transferable part

The recipe that got the workflow out of the file, with nothing building-specific
in it:

```bash
python -m blendkit extract  thing.blend -o thing.json
python -m blendkit report   thing.json --tree SomeNodeGroup
python -m blendkit codegen  thing.json -o build_thing.py
python -m blendkit rebuild  thing.json --save rebuilt.blend
python -m blendkit unpack   thing.blend -o textures/    # recover packed images
python -m blendkit verify   thing.blend          # extract -> rebuild -> compare
```

`verify` is the one that matters: it extracts, wipes to an empty file, replays,
and compares evaluated geometry object by object. It needs no knowledge of the
workflow, so it is how you find out whether an extraction can be trusted.

Two design choices make it survive version drift:

- **Node properties are captured by walking `node.bl_rna.properties`**, not from a
  hand-maintained table of node types. New or renamed properties come along
  automatically; that is what lets a file authored in Blender **3.3.6** rebuild
  under **bpy 5.0.1**.
- **IDs are referenced portably** as `{"__id__": "materials", "name": "w2"}`, so
  the JSON diffs cleanly in review and does not depend on pointer identity.

`report` output is worth reading before trusting anything downstream — it prints
each tree as indented pseudo-code with sockets, defaults, and multi-input ordering
resolved.

---

## 3. Validation

Ground truth is the original file evaluated under `bpy`, measured with
`bpy.data.meshes.new_from_object` on the evaluated depsgraph: vertex, edge and
polygon counts, world-space bounding box, and material slot list.

| check | result |
|---|---|
| `blendkit` IR replayed into an empty file, vs original | **145/145 exact** (29 buildings × 5 floor counts) |
| `blendkit verify` on the `.blend`, end to end | **58/58 objects**, worst coordinate drift **4.8e-07** |
| `blendkit codegen` scripts run standalone | **0 failures** (`b1`, `b3`, `b5`, `b30`, and all-29) |
| clean API, both backends vs measured truth | **290 comparisons, 0 failures** |
| material slot order and names | **58/58** |
| GN backend vs `direct` backend agree | **87/87** |
| off-preset footprints (1×1 … 6×6, up to 40 floors) | **5/5** |
| `Floors` re-evaluated live on one object | **5/5** |
| all 29 materials build with a complete Principled BSDF | **29/29** |
| texture slots resolving against unpacked images | **93/93 real, 0 placeholders** |

Reproduce with:

```bash
python ../_inspect/12_clean_api_test.py
python ../_inspect/14_textured_test.py
python ../_inspect/15_render.py
```

Two real bugs were caught this way, both invisible in the viewport:

- **Multi-input link order.** `Join Geometry` evaluates its links in *descending*
  `multi_input_sort_id`, and Blender hands that id out in link-*creation* order.
  Linking wall 0 first therefore made it evaluate *last*, silently permuting the
  realized mesh's material slots. Branches are now linked in reverse
  (`_link_branches`).
- **The missing empty slot.** `direct` produced `['w4', 'w3']` where Blender
  produces `['w4', None, 'w3']`. Diagnosed by elimination — the object's base mesh
  was not the source, and every panel has exactly one material — then confirmed
  with a probe showing the `None` slot owns zero polygons.

---

## 4. What cannot be reproduced exactly

Honest list, worst first — shorter than expected, because the textures turned out
to be recoverable.

**1. Nothing, if you extract the textures first.** The 113 images are *packed*
into the source file, so their original bytes are recoverable:

```bash
python -m blendkit unpack "Buildings Generator.blend" -o out/textures
```

That writes 112 files, 141.6 MB, byte-for-byte identical to the originals — it
copies `PackedFile.data` rather than re-encoding through `Image.save()`, which
would recompress the PNGs and lossily re-encode the JPEGs. Files are named by
image datablock name, which is exactly what `texture_dir=` looks up, so all
**93/93 texture slots across the 29 materials resolve to real pixels, 0
placeholders**. Without that folder you get complete, renderable materials with
neutral stand-ins instead.

The genuinely unrecoverable items are smaller than they first appear:

**2. The HDRI world.** `spruit_sunrise_4k.exr` is *not* packed — it is referenced
by an absolute path from another machine (`C:\Users\asus\Documents\KeyShot
10\...`). The path is recorded; the file is not in the .blend and cannot be
recovered from it. This is the one asset that is actually lost.

**3. Bit-exact vertex coordinates.** The IR stores coordinates rounded to 6
decimal places, so a replayed mesh can differ from the original in the 7th digit.
Measured worst case across all 58 objects is **4.8e-07** — about one float32
epsilon at these magnitudes, and far below any modelling tolerance. `verify`
therefore compares coordinates against a tolerance and reports the worst drift
rather than pretending to exactness it does not have.

**4. Colour-management tags on some images.** The original was written by Blender
3.3.6 and several images carry a colorspace enum value that 5.0.1 does not
recognise; loading the file emits `bpy.rna WARNING current value '-1' matches no
enum in 'ColorManagedInputColorspaceSettings'`. The warning comes from the
*original file*, not from the rebuild, and is benign — but the affected images fall
back to a default colorspace rather than whatever 3.3.6 meant.

**5. Version drift in general.** Some 3.3-era socket names and node defaults have
moved in 5.0. `blendkit` handles this by introspecting RNA and skipping properties
that no longer exist (recorded as warnings), which is why the replay succeeds —
but a graph that *depends* on a removed behaviour would not survive, and the
warning list is the place to look.

Reproduced, but worth flagging as odd rather than intentional:

**6. The unused empty material slot** (§1). Faithful by default; pass
`empty_slot=False` to `direct.build_mesh_data` for a tidy slot list instead of an
accurate one.

**7. The vestigial `uv_map` attribute.** `direct.py` writes a real `UVMap` layer
from the captured panel UVs, which is more useful than what the original does. The
original's `FLOAT_VECTOR`/`CORNER` attribute is written but never read; it is not
reproduced as such because reproducing it would mean deliberately writing dead
data.

**8. Deliberate non-copies.** `Floors` as a group input, one generator instead of
29 graphs, the dangling wall branches dropped (available via
`include_orphan_walls=True`), and the missing `b24` / unreferenced `fc22` left as
found. These are improvements, not fidelity gaps — the `blendkit` layer replays
the file exactly as authored if that is what you want.

---

## 5. Applying this to another `.blend`

The procedure, in order:

1. **`blendkit extract`** it, then **`report`** it. Read the report before
   anything else — it tells you which trees exist, what their interfaces are, and
   what is wired to what.
2. **`blendkit verify`** it. If the round trip is not clean, the extraction is
   incomplete and any rewrite built on it inherits the gap.
3. **Find the parameter surface.** Look for modifier inputs, drivers, and node
   values that differ between otherwise-identical graphs. In this file that meant
   noticing 29 graphs shared one shape and differed only in constants — which
   turned "29 graphs" into "one graph plus a table".
4. **Measure ground truth** on the original across the parameter range, and store
   it. Every claim afterwards gets checked against it.
5. **Write the clean API** against that table, not against the node graph.
6. **Cross-check with a second implementation.** The `generator`/`direct` split
   found bugs that a single implementation validated against itself would not
   have.

Step 6 is the one people skip, and it is where both of the material-slot bugs
above turned up.
