# Stylized Tree Generator, reverse-engineered into Python

A commercial Blender asset — a 313-node Geometry Nodes tree generator with 36
parameters, 26 node groups, 31 materials and 12 leaf textures — read out of its
`.blend` and rebuilt from baked data. **The original file is not needed at
runtime.** The graphs, the materials and the artwork all ship inside the package.

Two packages, deliberately separate:

- **`blendkit`** — workflow-agnostic. Turns *any* `.blend` into JSON and back.
  Knows nothing about trees.
- **`stgtree`** — this asset's API, built on the data `blendkit` extracted.

## Proof

Both sides run in one process and one Blender build (5.0.1), evaluated under the
same conditions:

```
python validate_against_source.py          # geometry
python render_proof.py                     # appearance
```

```
12/12 presets reproduce exactly            every vertex, bit for bit
12/12 also match batched                   all twelve in one depsgraph update
12/12 renders are pixel-identical          worst channel difference 0.0000
```

`validate_against_source.py` compares topology, material slots, attribute names and
every vertex position, plus a SHA-256 of the packed float32 coordinates. It samples
both sides the same way — each object alone, three times, then all twelve in one
depsgraph update — because one preset's floats depend on that condition (item 6
below), and comparing an isolated rebuild against a batched original would measure
the harness rather than the rebuild.
`render_proof.py` renders each preset from the original and from the rebuild through
an identical scene it builds from nothing — same camera numbers, same sun, Cycles
CPU, denoising off, fixed seed — and diffs the images, which is the only way to test
the parts a vertex hash cannot reach: materials, image textures, UVs, the alpha
cutout on the leaf cards, and the three baked normal attributes the leaf shaders
read. Output lands in `out/proof/`, including a source | rebuilt | 10× difference
contact sheet.

## Quick start

```python
import stgtree

gen = stgtree.tree(height=9.5, leaves_material="leaves03")
obj = gen.build()
```

```python
gen = stgtree.preset("Birch")            # one of 12 recovered configurations
gen.set(**{"leaves.density": 30, "branches.seed": 7})
gen.build()
gen.add_wind(wind_speed=1.4)             # second modifier
print(gen.stats())
```

Parameters take dotted names because nine of them collide — three separate sockets
are called `Density`. Bare names work where they are unambiguous.

```python
stgtree.bush(**{"leaves_block.scale": 1.4})   # the canopy-block generator
stgtree.generator.build_all_presets()         # all 12, laid out in a row
```

`scale=` would be the *object's* scale, and because the bush graph also has a
`leaves_block.scale` parameter, passing it bare raises rather than guessing.

## Command line

The same thing without writing code. Any parameter the API takes, `--param` takes.

```bash
python -m stgtree list
```

```bash
python -m stgtree build Birch --param leaves.density=30 -o out/birch.blend
```

| verb | does |
| --- | --- |
| `list` | the 12 presets, their original object names, parameter counts, extra modifiers |
| `params [preset]` | that preset's 36 (or 16) values, flat and dotted |
| `build [preset]` | one tree or bush; `--param`, `--bush`, `--wind`, `--realize`, `--name`, `-o` |
| `build-all` | all 12 on a grid; `--spacing`, `-o` |
| `quirks` | `quirks.report()` — the nine deliberate oddities and the seven real limits |

## Layout

```
python_api/
  blendkit/            the generic toolkit  (.blend <-> JSON <-> live datablocks)
    ir.py              extract:  datablocks -> plain dicts
    rebuild.py         rebuild:  plain dicts -> datablocks
    codegen.py         IR -> standalone Python source
    report.py          IR -> readable text
    cli.py             extract | unpack | report | codegen | rebuild | verify
  stgtree/             the tree API
    params.py          36 parameters as nested dataclasses
    presets.py         the 12 recovered configurations
    generator.py       object + modifier + evaluation
    nodegroups.py      rebuild the graphs into the current file
    quirks.py          odd behaviour reproduced on purpose, and the real limits
    data_io.py         the baked data; imports no bpy
    cli.py             list | params | build | build-all | quirks
    data/              stg_ir.json.gz (123 KiB), presets.json (44 KiB)
    textures/          12 leaf textures
  validate_against_source.py    geometry proof
  render_proof.py               appearance proof
  probe_stages.py               stage-by-stage diff, for when something is off
  probe_origin.py               finds the earliest node that differs
  bake_data.py                  IR -> the package's data/ payload
  WORKFLOW.md                   how the tree generator actually works
```

## Regenerating from the source file

Three commands, in order. `out/` must exist.

```bash
mkdir -p out
python -m blendkit extract "<path>/stylizedTreeGeneratorAssets_Rei.blend" -o out/stg.json
python bake_data.py out/stg.json
python validate_against_source.py
```

`extract` writes ~2.8 MB of JSON; `bake_data.py` compresses it to the 123 KiB
payload the package ships and derives `presets.json` — 13 recorded configurations
(12 drivable plus the one baked object) and 4 parameter schemas. Run all three from
inside `python_api/`.

## Applying this to another .blend

`blendkit` has no knowledge of this asset. On a new file:

```bash
python -m blendkit extract other.blend -o out/other.json
python -m blendkit report  out/other.json --detail     # read what is in there
python -m blendkit verify  other.blend                 # extract, rebuild, compare
python -m blendkit codegen out/other.json -o other_rebuild.py
```

`verify` is the one that matters: it extracts, rebuilds into an empty file, and
compares the evaluated geometry, so it tells you whether the round-trip is faithful
*before* you build an API on top of it. `codegen` emits standalone Python that
recreates the datablocks with no dependency on `blendkit` at all.

What `stgtree` adds on top is the part that cannot be automated: reading the graph
to work out what the parameters *mean*, which is where the section headers, the
dangling seed nodes and the misleading `cast_shadows` came from.

Two general extractor lessons are worth carrying to the next file, because both
failed silently and both produced plausible-but-wrong geometry rather than an error:

- **Dynamic socket lists.** Blender 4.x keeps variable sockets in per-node
  collections (`capture_items`, `state_items`, `repeat_items`, `bake_items`,
  `index_switch_items`, `enum_items`, For-Each `*_items`) rather than in RNA
  properties. Skip them and a rebuilt node comes back with too few sockets, so
  links land on a *lower-indexed* socket and the graph evaluates to something
  reasonable and different. This cost 45% of the geometry until it was found.
  `blendkit` discovers them generically — any COLLECTION property whose type has a
  `new()` function — so nothing is hardcoded. Zone nodes are paired back up with
  `pair_with_output()`, though this particular file has none.
- **Never round coordinates.** Vertex positions are float32 on both sides, so full
  precision round-trips exactly. Rounding to six decimals looks harmless — well
  under a millimetre — but a base mesh feeds a procedural graph, and noise sampled
  at a position, distributed points and merge-by-distance thresholds all amplify it.

## What cannot be reproduced exactly

`stgtree.quirks.UNREPRODUCIBLE` carries this list in code, with the measurements.
Nothing here affects the geometry or the renders above.

**1. Socket identifiers.** The source has `Input_2`, `Input_53`, `Socket_0`; a
rebuilt group gets `Socket_0`, `Socket_1`, `Socket_2` in the same order.
`NodeTreeInterface.new_socket()` assigns the identifier and
`identifier` is read-only — no API can request a specific one. Order, names, types,
defaults, ranges and behaviour are identical (verified exact for all 278 interface
items across 26 groups). It only bites if you point an *existing* `.blend`'s
modifier at a rebuilt group, since that modifier's stored `Input_NN` keys no longer
resolve. `stgtree.nodegroups.translate()` rekeys by interface position and the
generator calls it for you.

There is a trap inside this one worth naming: a 4.2 file names its old sockets
`Input_NN` and its post-4.0 additions `Socket_0`/`Socket_1` — and Blender now
generates exactly those strings for *different* sockets. Looking a value up by
identifier therefore returns the wrong socket, silently. Position is the only
reliable key.

**2. A duplicate multi-input link.** `Scatter STG` feeds the same Reroute output
into the same `Join Geometry` multi-input socket twice (sort ids 1 and 2). The
rebuild produces 39 of its 40 links, because `NodeLinks.new()` identifies a link by
its endpoint pair and asking twice is a no-op. Confined to a group no object in the
file uses.

**3. A link Blender 5.0 repairs on load.** Opening the 4.2-era source prints
`Repairing invalid state in node link from Group Input.031:Input_60 to Clamp:Value`.
The rebuild starts from the repaired state, so the rebuilt graph is the one 5.0
considers valid — arguably more correct, but not byte-identical to 4.2. No observed
effect.

**4. One baked object.** `STG_presetTreeBlock.001` is a canopy with the generator
already applied — 5060 verts carrying the baked normal attributes. Applying a
modifier discards its parameters and nothing in the file records what they were, so
it cannot be offered as a preset, only as mesh data. It ships in the IR as geometry
and is listed in `stgtree.presets.BAKED_ASSETS`. `BlockParams` plus
`Object Rotation to Normals` gets close.

**5. Cross-version float detail.** Every position comes from Blender's own Noise
Texture, Random Value and Distribute Points on Faces. On one version the two sides
agree exactly, as measured above. Across versions Blender may change a hash or a
distribution: same character, different detail. That is equally true of the original
file.

**6. Threaded evaluation order.** What is missing here is a *guarantee*, not a match.
One preset, `STG_presetBirch.001`, evaluates to different floats depending on what
else Blender is evaluating at the same time — measured *in the original file*, no
rebuild involved. Alone it is stable at `900851070c5ea513` over six forced
re-evaluations. Evaluated in one depsgraph update together with the other eleven
presets it is `de4ac95212e47f60`. Re-tagged alone while the others sit cached it came
out `24e94dfc34d8b58e` once in six. The three differ by 2.146e-06 across 178 of its
6100 verts, all leaf cards on `leaves03`; the other eleven presets give one hash under
all three conditions.

Float addition is not associative and Blender splits geometry-node work across
worker threads, so the accumulation order depends on how much other work is in
flight. Nothing about the graph is involved — parameters, modifier stack and the
canopy hull feeding the leaves are identical, and the hull is bit-identical between
source and rebuild (`Delete Geometry.002`: 1054/2276/1226, delta 0). Birch simply
sits near a rounding boundary in `Distribute Points on Faces`.

The rebuild tracks the behaviour rather than being defeated by it: measured under both
conditions, rebuilt Birch gives `900851070c5ea513` alone and `de4ac95212e47f60`
batched — the original's own two hashes, exactly. Hence both lines in the proof above.

Worth stating plainly, because it was mistaken for a rebuild defect first: the
validator originally compared isolated sources against a rebuilt side that quietly
accumulated all twelve objects in one scene, and reported Birch as the one preset that
would not match. **"Bit for bit" is only meaningful between evaluations made under the
same conditions** — so both sides are now sampled under both.

**7. Editor state.** Which node was active, view offsets and zoom, asset-browser
catalogue entries and preview thumbnails. `blendkit` records node location, size,
colour, frame parenting, mute and hide — everything that affects reading or
evaluating a graph — but not the window it was read in. The rebuilt groups are laid
out exactly as the author left them; they are simply not registered as browsable
assets.

## Quirks reproduced on purpose

Nine of them, in `stgtree.quirks.QUIRKS` with the consequence for each. The ones
that will surprise you:

- `branches.density` is a **candidate** count. A probability-0.6 cull and endpoint
  trimming mean you get about `0.6 × density × (0.95 − start_from)` branches — about
  8 at the default of 20. `secondary_branches.density` has probability 1.0 and so
  behaves literally.
- `cast_shadows=False` **deletes** the canopy hull rather than making it
  shadow-invisible.
- `display_blocks` defaults to False but 7 of the 9 tree presets set it True — it is
  what stops you seeing through the canopy. Starting from `TreeParams()` instead of
  a preset gives a noticeably thinner tree.
- `random_generator` misses three sections, because three Math nodes that add it in
  are wired to nothing.

```python
from stgtree import quirks
print(quirks.report())
```
