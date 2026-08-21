# Rock_GN → Python

`blender/Rock_GN.blend` reverse-engineered into a reusable Python API, plus the
general tooling that did the reverse-engineering.

The original .blend is **not needed at runtime** and is never opened. Node trees,
materials, scene state, textures and the authored ground mesh all ship as
generated Python data.

The reconstruction is **vertex-exact**: `pos_sha256` matches the source file for
both the single rock (24 578 verts) and the realized rock field (2 164 701 verts).

---

## Use it

```python
import rockgen                       # python_api/ on sys.path

rock = rockgen.rock(seed=6)          # one rock, still procedural
print(rockgen.measure(rock))         # {'vertices': 24578, 'pos_sha256': ...}

field = rockgen.scatter(variants=8)  # ground + scattered rocks
rockgen.save("out.blend")
```

The library builds itself on first call. Geometry stays procedural — read it with
`measure()`, freeze it with `bake()`.

The nine parameters `Rock_GN` exposes, all plain keywords:

```python
rockgen.rock(seed=12, slice_strength=3.0, cut_radius=2.0,
             cut_distance_min=1.3, cut_subdivisions=1,
             slice_scale=(0.5, 0.5, 1.5), voronoi_scale=(0.5, 0.5, 1.0),
             material="RockGen")
```

With no arguments at all, `rock()` is checksum-identical to the .blend. Typos
raise instead of being silently ignored.

`scatter()`'s knobs are *interior* nodes of the tree rather than a public
interface, so they are addressed by node name and index and verified on write;
`strict=True` (default) raises if one fails to apply. Lowering `variants` cuts
build time — it is how many full rock evaluations the repeat zone runs — but not
output size: the ground scatters the same 88 instances either way, so you get
~2.2 M vertices from a less varied library rather than fewer vertices.

---

## Read about it

| | |
|---|---|
| **[WORKFLOW.md](WORKFLOW.md)** | How the workflow actually works — the cut/slice stages, the attribute masks, the parameter flow, and the quirks |
| **[LIMITS.md](LIMITS.md)** | What does not reproduce exactly, and why. Read this before trusting a render |

Short version of the mechanism: **the rock is never modelled, it is carved.** A
cube is inflated to a smooth blob, then shrink-wrapped onto a Poisson-scattered
cloud of overlapping ico-spheres — the spheres are the chisel — and finally
displaced along its normals by a `DISTANCE_TO_EDGE` Voronoi, whose
piecewise-linear field is what produces flat chipped facets rather than bumps.

---

## Apply it to a different .blend

The extraction is generic; nothing in `tools/` knows about rocks.

```bash
python tools/extract.py path/to/other.blend out/mypkg
```

Four stages — dump → images → codegen → verify:

1. **dump** reflects over `bpy.data`, capturing each node's RNA properties
   generically rather than from a per-type whitelist, which is why it survives
   node types it has never seen.
2. **images** writes pixel data out of the .blend's packed blocks, so original
   absolute texture paths stop mattering.
3. **codegen** emits one module per tree holding a plain `SPEC` dict — pure data,
   importing no `bpy`.
4. **verify** rebuilds into an empty file and diffs node sets, every link by
   socket index, socket defaults, colour ramps and curve mappings. Non-zero exit
   means drift, and it names what drifted.

Add `--meshes ObjA,ObjB` when authored geometry feeds the workflow.

Emitting *data* rather than imperative `nodes.new(...)` calls keeps the output
diffable and puts all version-compat logic in one runtime, so a Blender API
change is fixed once instead of in every generated file.

**Proven on a second, unrelated file:** `Terrain Generator GeoNodes.blend`
(4 trees, 65 nodes, 7 packed textures) extracts to `TOTAL ISSUES: 0` with no
rock-specific code.

---

## Layout

```
python_api/
  rockgen.py              the front door — start here
  blendnodes/             generic, project-agnostic runtime
    runtime.py              spec -> live datablocks
    images.py               image specs -> bpy.data.images
    meshdata.py             compressed mesh blobs -> meshes
    modifiers.py            node-group modifier helpers
  rock_generator/
    api.py                  rock-specific operations
    params.py               RockParams / ScatterParams
    trees/                  GENERATED node-tree specs
    meshes/                 GENERATED authored mesh data
tools/
  extract.py              one-command pipeline (dump -> images -> codegen -> verify)
  dump_nodetree.py        .blend -> JSON IR
  export_images.py        packed textures -> files + specs
  export_mesh.py          authored geometry -> compressed specs
  codegen.py              IR -> Python spec modules
  verify_rebuild.py       structural diff, spec vs rebuilt
  verify_behaviour.py     vertex-exact diff vs the original .blend
  explain_tree.py         human-readable tree dump
reports/                  dumps and recorded ground truth
```

`trees/` and `meshes/` are machine-generated and not meant to be read; they are
the extracted workflow. Regenerate them rather than editing them.

---

## Verify it

```bash
python tools/verify_rebuild.py python_api/rock_generator --all   # structural
python tools/verify_behaviour.py                                 # vertex-exact
```

Current state — structural, all 8 trees (564 nodes):

```
Compositing Nodetree [20]  OK      Dirt [89]              OK
Distribute Rocks [76]      OK      Rock_GN [61]           OK
RockyDirt [76]             OK      StorePosition [8]      OK
MATERIAL Material.001 [94] OK      MATERIAL RockGen [140] OK
TOTAL ISSUES: 0
```

Behavioural, against the original .blend:

| Object | Verts | Polys | `pos_sha256` |
|---|---|---|---|
| `Rock_GN` | 24 578 | 24 576 | `3db76ddcc9dc5158` |
| `Plane` (realized) | 2 164 701 | 2 164 420 | `570aa27af4ab246e` |

`pos_sha256` is order-sensitive, so a match means every vertex is in the same
place *and* the same slot — a stronger claim than visual equivalence.
