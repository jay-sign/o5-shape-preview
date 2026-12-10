"""Static description of every generator under ``generators/``.

This module deliberately imports **no bpy**. The agent process reads it to
answer "what can I build, and what are the traps" without loading a 200 MB
Blender runtime; the Blender subprocess reads it to know what to put on
``sys.path``.

Everything here was verified by importing and building each generator under
``.venv`` (bpy 5.0.1). The ``quirks`` strings are the facts that decide whether
output looks right, lifted out of the generators' own READMEs — a model will not
find them on its own.
"""

from __future__ import annotations

import sys
from dataclasses import dataclass, field
from pathlib import Path


# ---------------------------------------------------------------------------
# paths
# ---------------------------------------------------------------------------

SHAPE_TOOLS_DIR = Path(__file__).resolve().parent
EXP_ROOT = SHAPE_TOOLS_DIR.parent
GENERATORS_DIR = SHAPE_TOOLS_DIR / "generators"
PROMPTS_DIR = EXP_ROOT / "prompts"
REPO_ROOT = EXP_ROOT                   # shape_tools/ lives in the project root

# Detect runtime Python vs bundled Python vs development (.venv)
if sys.executable and Path(sys.executable).is_file() and "python" in Path(sys.executable).name.lower():
    VENV_PYTHON = Path(sys.executable).resolve()
else:
    _bundled_python = (
        EXP_ROOT / "python" / "python.exe"
        if sys.platform == "win32"
        else EXP_ROOT / "python" / "bin" / "python3"
    )
    if _bundled_python.exists():
        VENV_PYTHON = _bundled_python
    elif sys.platform == "win32":
        VENV_PYTHON = REPO_ROOT / ".venv" / "Scripts" / "python.exe"
    else:
        VENV_PYTHON = REPO_ROOT / ".venv" / "bin" / "python"

#: Texture assets that ship inside the generators. They live here rather than in
#: ``generators.py`` because ``surfaces.py`` needs them and must stay bpy-free.
TERRAIN_ASSETS = GENERATORS_DIR / "Terrain Generator" / "assets"
BUILDING_TEXTURES = GENERATORS_DIR / "Building Generator" / "python_api" / "out" / "textures"
LEAF_TEXTURES = (
    GENERATORS_DIR / "Stylized Tree Generator" / "python_api" / "stgtree" / "textures"
)


# ---------------------------------------------------------------------------
# spec
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class GeneratorSpec:
    """One generator, described well enough to call it and to prompt about it."""

    key: str
    module: str
    subdir: str
    summary: str
    signature: str
    presets: tuple[str, ...] = ()
    param_help: str = ""
    quirks: tuple[str, ...] = ()
    docs: tuple[str, ...] = ()
    emits_instances: bool = False
    approx_seconds: float = 1.0
    glb_safe: bool = True
    needs_setup: str = ""
    heavy: bool = False

    @property
    def path(self) -> Path:
        """Directory to put on ``sys.path`` so ``import <module>`` resolves."""
        return GENERATORS_DIR / self.subdir

    def doc_paths(self) -> list[Path]:
        return [GENERATORS_DIR / d for d in self.docs]


# ---------------------------------------------------------------------------
# the seven
# ---------------------------------------------------------------------------

SPECS: dict[str, GeneratorSpec] = {}


def _add(spec: GeneratorSpec) -> None:
    SPECS[spec.key] = spec


_add(GeneratorSpec(
    key="rock",
    module="rockgen",
    subdir="Rock Generator/python_api",
    summary=(
        "Procedural rocks and boulders, vertex-exact rebuild of Rock_GN. Also does "
        "Poisson-scattered rock fields over a ground mesh and a sculpted terrain patch."
    ),
    signature=(
        "rockgen.rock(name='Rock', location=None, scale=None, size=2.0, exact=True, "
        "collection=None, seed=0, slice_strength=3.0, cut_radius=2.0, cut_distance_min=1.3, "
        "cut_subdivisions=1, slice_scale=(0.5,0.5,1.5), voronoi_scale=(0.5,0.5,1.0), "
        "material='RockGen')"
    ),
    param_help="""\
seed                int    changes the rock's shape entirely; the main knob
size                float  overall scale in Blender units (default 2.0)
slice_strength      float  how hard the Voronoi cuts bite; higher = more angular
cut_radius          float  size of each chip taken out of the blank
cut_distance_min    float  minimum spacing between cuts; lower = busier surface
cut_subdivisions    int    surface density before displacement (0-3; cost grows fast)
slice_scale         vec3   anisotropy of the cuts; (0.5,0.5,1.5) = tall slabs
voronoi_scale       vec3   anisotropy of the cell noise; flatten Z for flat stones
material            str    'RockGen' by default

rockgen.scatter(ground=None, name=None, collection=None, strict=True, **params)
    Rock field over a ground mesh. Interior-node knobs, verified on write.
rockgen.terrain(name=None, collection=None)
    The sculpted terrain patch with its hand-painted density weights.
""",
    quirks=(
        "rockgen.variants(count) defaults to count=32, which evaluates a full rock per "
        "iteration and produces ~2.2M vertices. Use 4-8 while iterating.",
        "With no arguments at all, rock() is checksum-identical to the source .blend's "
        "Rock_GN object (24578 verts, pos_sha256 3db76ddcc9dc5158).",
        "scatter()'s knobs are interior nodes addressed by node name + socket index, not "
        "group inputs. They are verified on write and strict=True raises if one misses.",
        "The library builds itself on first use; there is no setup call to forget.",
    ),
    docs=("Rock Generator/README.md", "Rock Generator/LIMITS.md"),
    approx_seconds=2.8,
))

_add(GeneratorSpec(
    key="tree_stylized",
    module="stgtree",
    subdir="Stylized Tree Generator/python_api",
    summary=(
        "Stylized/anime tree and bush generator: 313-node graph, 36 parameters, 12 recovered "
        "presets, 12 packaged leaf textures. Reproduces its source bit-for-bit."
    ),
    signature=(
        "stgtree.preset('Birch').set(**dotted).build(collection=None, texture_dir=None)  |  "
        "stgtree.tree(height=9.5, leaves_material='leaves03').build()  |  "
        "stgtree.bush(**{'leaves_block.scale': 1.4})"
    ),
    presets=(
        "Birch", "Bush Big", "Bush Small", "Tree Big Fantasy", "Tree Big",
        "Tree Fantasy Mid", "Tree Fantasy Mid 2", "Tree Fantasy Mid 3",
        "Tree Fantasy Small", "Tree Fantasy Small 2", "Tree Fantasy Small 3",
        "Stylized Tree Generator",
    ),
    param_help="""\
Parameters use DOTTED names because nine of them collide - three separate
sockets are called 'Density'. Bare names work only where unambiguous.

height                   float  trunk height in Blender units
branches.density         int    CANDIDATE count, not a result (see quirks)
branches.seed            int    reshapes the branch layout
secondary_branches.density  int  behaves literally (probability 1.0)
leaves.density           int    leaf cards per branch
leaves_material          str    'leaves01'...'leaves12' (packaged textures)
leaves_block.scale       float  canopy block size (bush generator)
display_blocks           bool   solid canopy blocks; see quirks
cast_shadows             bool   see quirks - it is NOT a shadow toggle
random_generator         int    global reseed, but misses three sections

gen.add_wind(wind_speed=1.4)   adds a second modifier
gen.stats()                    counts and parameter dump
stgtree.build_all_presets()    all 12 laid out in a row
""",
    quirks=(
        "branches.density is a CANDIDATE count. A probability-0.6 cull plus endpoint trimming "
        "means you get about 0.6 * density * (0.95 - start_from) branches - roughly 8 at the "
        "default of 20. secondary_branches.density has probability 1.0 and behaves literally.",
        "cast_shadows=False DELETES the canopy hull rather than making it shadow-invisible.",
        "display_blocks defaults to False but 7 of the 9 tree presets set it True - it is what "
        "stops you seeing through the canopy. Starting from TreeParams() instead of a preset "
        "gives a noticeably thinner tree.",
        "random_generator misses three sections because three Math nodes that add it are wired "
        "to nothing.",
        "scale= would be the object's scale; the bush graph also has leaves_block.scale, so "
        "passing 'scale' bare raises rather than guessing.",
        "Preset 'Birch' evaluates to slightly different floats depending on what else Blender "
        "is evaluating concurrently (threaded float accumulation). This is true of the source "
        "file too; it is not a bug and the deltas are ~2e-06.",
    ),
    docs=(
        "Stylized Tree Generator/python_api/README.md",
        "Stylized Tree Generator/python_api/WORKFLOW.md",
    ),
    approx_seconds=8.2,
))

_add(GeneratorSpec(
    key="tree_albero",
    module="albero_api",
    subdir="albero_tree_generation",
    summary=(
        "Realistic tree generator with fine control over trunk, branches, twigs, leaves and "
        "needles - 90 named parameters, 11 presets, optional wind."
    ),
    signature=(
        "albero_api.create_tree(name='Albero', height=17.3, preset='Tree_01', "
        "parameters={...}, bark_material=None, leaf_material=None, collection=None)"
        " -> AlberoTree(.object, .set(**params))"
    ),
    presets=tuple(f"Tree_{i:02d}" for i in range(11)),
    param_help="""\
90 readable aliases map onto the source's opaque socket ids. The useful ones:

height                       float  passed to create_tree(), not parameters
trunk_radius_bottom/_top     float  taper
trunk_noise_scale/_amount    float  trunk wobble
trunk_resolution             int    radial segments
branch_count                 int    literal count
branch_length                float
branch_start_position        float  0-1 up the trunk
branch_end_position          float  0-1
branch_probability           float  0-1 cull
branch_seed                  int
branch_radial_distribution   float  spiral vs whorl
branch_randomness            float
branch_shape                 float
twig_count / twig_length / twig_angle / twig_seed
leaves_enabled               bool
leaf_count                   int
leaf_material                Material
needles_enabled              bool   conifer mode
needle_count / needle_x_scale / needle_y_scale / needle_angle
wind_enabled / wind_force / wind_angle

Any source socket id ('Input_14') is also accepted.
albero_api.available_parameters() returns the full interface with ranges.
""",
    quirks=(
        "create_tree() rebuilds the entire 10-tree node closure from JSON on EVERY call - "
        "about 16 s. Build one and instance it rather than calling it per tree.",
        "The source PBR bark/leaf textures were never packed and are unrecoverable; "
        "make_fallback_materials() supplies flat bark and leaf colours. Pass your own "
        "bark_material / leaf_material for anything better.",
        "height is a create_tree() keyword, not a parameters= entry: it sets the trunk "
        "Curve Line's end point.",
        "Group names are prefixed (default the object name) so repeated calls do not collide.",
    ),
    docs=("albero_tree_generation/README.md",),
    approx_seconds=16.0,
))

_add(GeneratorSpec(
    key="building",
    module="buildings",
    subdir="Building Generator/python_api",
    summary=(
        "29 preset city buildings with photographic facade panels, plus off-preset "
        "rectangular and hand-authored footprints. Two backends (Geometry Nodes and direct "
        "bmesh) that agree exactly."
    ),
    signature=(
        "buildings.build(preset='Building 1', floors=3, mesh=False, name=None, "
        "collection=None, realize=False, texture_dir=None)  |  "
        "buildings.BuildingGenerator.box(width=2, depth=3, floors=20, material='w6', "
        "bay=1.0).build()"
    ),
    presets=tuple(f"Building {i}" for i in range(1, 30)),
    param_help="""\
preset       str   'Building 1'..'Building 29'
floors       int   1-512; ONE FLOOR IS ONE PANEL, see quirks
mesh         bool  True evaluates in Python via bmesh, no modifier (headless/export)
realize      bool  realize instances into a plain mesh
texture_dir  str   directory of unpacked facade images; without it you get
                   complete but neutral stand-in materials
name, collection

BuildingGenerator.box(width, depth, floors, panel=None, material='w6', bay=1.0)
    Any rectangular footprint at any bay size - footprints the original file
    cannot express. Hand-authored WallPlacement lists cover L-shapes etc.
buildings.BuildingGenerator.set_floors(obj, 12)  - Floors is a live group input
buildings.PRESET_ORDER, buildings.PRESETS, buildings.get_preset(name)
""",
    quirks=(
        "ONE 'floor' UNIT IS ONE PANEL, and the panel textures are photographs that already "
        "depict 15-20 storeys of windows each. So floors=3 reads as a mid-rise, not a "
        "three-storey walk-up. Scale accordingly.",
        "THE OUTPUT IS NOT IN METRES. A preset is roughly one bay wide per panel and one unit "
        "tall per floor, so 'Building 1' at floors=1 measures about 1.1 x 2.1 x 1.1 - "
        "doll's-house next to an 11 m tree. Scale the object to the height you want "
        "(make('building', ..., scale=8.0)) or ask for many more floors; do not read the "
        "measurements as metres and conclude the generator is broken.",
        "The graph emits INSTANCES, not realized geometry, so a naive vertex count reads 0. "
        "Measure with realize, or pass realize=True / mesh=True.",
        "Object -> graph mapping is not the identity: Building 1-23 use b1-b23 but "
        "Building 24-29 use b25-b30. There is no b24.",
        "The evaluated mesh carries an unused empty material slot ahead of the slab's "
        "material (e.g. Building 5 realizes as ['w4', None, 'w3']). Faithful by default.",
        "16 of the 29 presets pin their floor slab to a single point, so they get one ground "
        "slab rather than a plate per storey.",
        "The object's own base mesh is ignored - no graph reads Group Input geometry.",
    ),
    docs=("Building Generator/python_api/README.md",),
    emits_instances=True,
    needs_setup=(
        "Facade photographs are auto-detected at "
        "'Building Generator/python_api/out/textures' (112 files, 141.6 MB) and "
        "shape_tools passes texture_dir for you. They carry ALL the visible detail - "
        "without them a building renders as a plain grey box. If that directory is "
        "ever missing, recover it byte-exactly:\n"
        "  cd 'generators/Building Generator/python_api'\n"
        "  python -m blendkit unpack '../buildings_generator/assets/Buildings Generator.blend' "
        "-o out/textures"
    ),
    approx_seconds=0.1,
))

_add(GeneratorSpec(
    key="terrain",
    module="terrain_generator",
    subdir="Terrain Generator/python",
    summary=(
        "Large noise-displaced terrain with a layered rock/grass shader that blends by "
        "surface slope. Ships extracted 4K rock and grass textures plus an HDRI."
    ),
    signature=(
        "terrain_generator.create_terrain_object(config=TerrainConfig(), "
        "textures=TerrainTexturePaths(), material_config=TerrainMaterialConfig(), "
        "name='Terrain', collection=None, replace=False)"
    ),
    param_help="""\
TerrainConfig (validated - out-of-range raises ValueError):
  seed             int    11
  vertices_x/_y    int    512   range 2-1000; 512x512 = 262144 verts
  subdivision      int    0     range 0-6, applied on top of the grid
  size_x/size_y    float  4.0   Blender units; scale the OBJECT for a big world
  scale            float  0.68  noise frequency; lower = broader landforms
  detail           float  15.0  range 0-15
  terrain_level    float  0.4   height of the general landmass
  ground_level     float  0.16  height of the flats
  crater_peaks     float  1.0   range -10..10; negative digs craters
  mountain_height  float  0.0   range 0-10
  rocky_surface    float  0.0   range 0-0.1 ONLY - small values, big effect
  terraces         float  0.0   range 0-1, stepped RGB-curve profile

TerrainMaterialConfig:
  rock_strength 0.09 (0-0.3), rock_scale 25.0 (>=1), grass_scale 5.0 (>=1),
  rock_color RGBA, grass_color RGBA, grass_covered 0.0 (0-0.3)

TerrainTexturePaths.from_directory('generators/Terrain Generator/assets')
  resolves rock_face_03 diff/rough/disp_4k, grass_03 Albedo/Normal/Roughness,
  forest.exr. Already extracted - just point at the folder.

Also: create_terrain_material(), create_terrain_geometry_group(),
create_environment_world(hdr), add_source_style_suns(), apply_terrain_config().
""",
    quirks=(
        "size_x/size_y default to 4.0 Blender units - that is a 4 m patch, not a landscape. "
        "Raise them or scale the object for anything world-sized.",
        "rocky_surface is clamped to 0-0.1. It feeds a SCREEN mix into the noise coordinate, "
        "so 0.05 already looks very rough.",
        "Grass vs rock is chosen by surface slope in the shader, not by a mask you paint. "
        "grass_covered biases the whole thing.",
        "The material uses displacement and procedural mixing, so it needs Cycles to look "
        "right and does not survive glTF export intact.",
        "Two Sun lights from the source scene are available via add_source_style_suns(), "
        "kept separate because lighting is presentation, not a generator dependency.",
    ),
    docs=("Terrain Generator/README.md", "Terrain Generator/WORKFLOW_REPORT.md"),
    glb_safe=False,
    approx_seconds=0.4,
))

_add(GeneratorSpec(
    key="cloud",
    module="cloud_generator",
    subdir="Cloud Generator/python_api",
    summary=(
        "Volumetric clouds: converts a mesh you supply into a displaced volume with a "
        "principled-volume material. Attaches to your geometry rather than creating its own."
    ),
    signature=(
        "cloud_generator.add_cloud_modifier(obj, parameters=CloudParameters(), "
        "material=None, name='Cloud Generator', modifier_name='Cloud Generator')"
    ),
    param_help="""\
CloudParameters (frozen dataclass):
  density                   float  3500.0  volume density
  noise_displacement_scale  float  0.16    surface break-up
  global_offset_strength    float  0.59    overall puffiness offset

The host object must be a MESH. Shape it first - the cloud takes the silhouette
of whatever you give it, so an ico-sphere reads as a puff and a stretched,
subdivided cube reads as a bank of stratus.

Also: build_cloud_node_group(name, material=None, replace=False),
ensure_cloud_material(name), set_cloud_parameters(modifier, params).
""",
    quirks=(
        "This generator does NOT create an object. It needs an existing MESH object and "
        "raises otherwise.",
        "Output is a VOLUME, not a mesh: vertex counts read 0 and it does not export to "
        "glTF at all. Keep clouds out of scene.glb or replace them with card geometry.",
        "Two interface sockets are intentionally left inactive, preserved from the source.",
        "Parameters are assigned via the interface socket's identifier, not brittle "
        "'Socket_#' names.",
    ),
    docs=("Cloud Generator/WORKFLOW_ANALYSIS.md",),
    emits_instances=True,
    glb_safe=False,
    approx_seconds=0.1,
))

_add(GeneratorSpec(
    key="city",
    module="city_api",
    subdir="The_City_Generator_2.4",
    summary=(
        "Whole-city generator: street grid, sidewalks, markings, crosswalks, buildings with "
        "facades and roofs, parks, street trees, lights, traffic and night lighting. 153 "
        "named parameters over 19 groups, plus per-block control by index or predicate."
    ),
    signature=(
        "City.grid(blocks=(5,5), block_size=70, jitter=0.0, seed=1, **params)  |  "
        "City.outline(points)  |  City.wrap(obj)  ->  .streets() .sidewalks() .buildings() "
        ".roofs() .parks() .trees() .traffic() .night() .set(**any) .stats() .bake_to_mesh()"
    ),
    param_help="""\
Groups: streets sidewalks markings crosswalks parking intersections
        street_lights traffic_lights railings street_trees buildings facades
        floor_plan building_extras roofs parks traffic toggles output

Discovery, at runtime:
  City.params(group='roofs')     list a group's parameters
  City.params(search='seed')     find parameters
  City.groups()                  all 19
  city.describe()                current values
  city.set(street_width=22)      any of the 153 by name
  city.get('street_width')

Common calls:
  city.streets(width=18, lanes=3, parking_lane_chance=0.8)
  city.buildings(floors=(4, 30), seed=12)
  city.trees(spacing=8, scale=(0.7, 1.4))
  city.traffic(cars=200, speed=(0.3, 0.8), headlights=True)
  city.night(street_lights=True, emission=3.0)
  city.windows(light_chance=0.8, curtains=0.4)

Per-block edits without Edit Mode, by index or predicate:
  city.set_floors(lambda i, c: c.length < 90, floors=45)
  city.make_park(faces=[0, 4]); city.delete_buildings(faces=[7])
  city.make_modern(...), city.make_low_poly(...), city.set_zshape(...)
  city.add_bus_lane(edges=...), city.no_crosswalk(points=...)

Output: city.stats(), city.bake_to_mesh(realize=True),
        city.separate_buildings(), city.bake_traffic(), city.save(path)
""",
    quirks=(
        "load_assets() appends the node group from a 565 MB .blend the first time anything "
        "needs it. Expect ~20 s and a large memory footprint. It is cached for the rest of "
        "the process - so never run city work inside a parallel fan-out.",
        "Values are coerced and range-clamped here; raw Blender raises TypeError if you pass "
        "lanes=3.0 to an int socket.",
        "Pass None to clear a collection/material/object socket; pass KEEP to leave it alone. "
        "They are different.",
        "The layout mesh is the input: faces are blocks, edges are streets, vertices are "
        "junctions. Per-face marks drive per-block behaviour.",
        "Output is instances plus traffic animation. Bake with bake_to_mesh(realize=True) "
        "before export, and bake_traffic() if the cars need to be static.",
    ),
    docs=(),
    emits_instances=True,
    glb_safe=False,
    approx_seconds=22.0,
    heavy=True,
    needs_setup=(
        "Appends from City_Generator2.0.blend (565 MB) on first use, ~20 s. Nothing to "
        "install, but treat it as expensive: one city per process, never in parallel."
    ),
))


# ---------------------------------------------------------------------------
# lookup helpers
# ---------------------------------------------------------------------------

KINDS: tuple[str, ...] = tuple(SPECS)

#: Kinds grouped by what they are for, so an agent can pick without reading it all.
FAMILIES: dict[str, tuple[str, ...]] = {
    "ground": ("terrain",),
    "rocks": ("rock",),
    "vegetation": ("tree_stylized", "tree_albero"),
    "architecture": ("building", "city"),
    "sky": ("cloud",),
}


def spec(kind: str) -> GeneratorSpec:
    """Look up a generator, with a useful error for typos."""
    try:
        return SPECS[kind]
    except KeyError:
        import difflib

        near = difflib.get_close_matches(kind, KINDS, n=3, cutoff=0.4)
        hint = f" Did you mean {' or '.join(near)}?" if near else ""
        raise KeyError(f"unknown generator {kind!r}; known: {', '.join(KINDS)}.{hint}") from None


def ensure_importable(*kinds: str) -> None:
    """Put the given generators' directories on ``sys.path``.

    Their folder names contain spaces, so they can never be packages; every
    caller has to do this. Call with no arguments to add all of them.
    """
    for key in (kinds or KINDS):
        path = str(spec(key).path)
        if path not in sys.path:
            sys.path.insert(0, path)


def load(kind: str):
    """Import and return a generator's module, adding its path first."""
    import importlib

    ensure_importable(kind)
    return importlib.import_module(spec(kind).module)


def catalogue(detail: bool = False) -> str:
    """Human/model-readable listing of every generator."""
    lines = []
    for family, keys in FAMILIES.items():
        lines.append(f"\n## {family}")
        for key in keys:
            s = SPECS[key]
            lines.append(f"\n### {key}  ({s.approx_seconds:.1f}s per build)")
            lines.append(s.summary)
            if s.presets:
                shown = ", ".join(s.presets[:6])
                more = f", ... ({len(s.presets)} total)" if len(s.presets) > 6 else ""
                lines.append(f"presets: {shown}{more}")
            lines.append(f"call: {s.signature}")
            if not s.glb_safe:
                lines.append("NOTE: does not survive glTF export intact - bake or realize first.")
            if detail:
                if s.param_help:
                    lines.append("\nparameters:\n" + s.param_help)
                if s.quirks:
                    lines.append("quirks:")
                    lines.extend(f"  - {q}" for q in s.quirks)
                if s.needs_setup:
                    lines.append("setup:\n  " + s.needs_setup.replace("\n", "\n  "))
    return "\n".join(lines).strip()


def describe(kind: str) -> str:
    """Everything known about one generator, for a specialist agent's context."""
    s = spec(kind)
    out = [f"# {s.key}  (module: {s.module})", "", s.summary, "", f"CALL: {s.signature}", ""]
    if s.presets:
        out += [f"PRESETS ({len(s.presets)}): " + ", ".join(s.presets), ""]
    if s.param_help:
        out += ["PARAMETERS", s.param_help, ""]
    if s.quirks:
        out += ["QUIRKS - these decide whether the output looks right:"]
        out += [f"  {i}. {q}" for i, q in enumerate(s.quirks, 1)]
        out += [""]
    if s.needs_setup:
        out += ["SETUP", "  " + s.needs_setup.replace("\n", "\n  "), ""]
    out += [
        f"COST: ~{s.approx_seconds:.1f}s per build."
        + ("  HEAVY - one per process, never parallel." if s.heavy else ""),
        f"EMITS INSTANCES: {s.emits_instances}"
        + ("  (measure with realize or vertex counts read 0)" if s.emits_instances else ""),
        f"GLB SAFE: {s.glb_safe}"
        + ("" if s.glb_safe else "  (bake/realize, or substitute, before scene.glb export)"),
    ]
    if s.docs:
        out += ["", "FURTHER READING (use read_generator_docs):"]
        out += [f"  {d}" for d in s.docs]
    return "\n".join(out)


__all__ = [
    "GeneratorSpec", "SPECS", "KINDS", "FAMILIES",
    "spec", "ensure_importable", "load", "catalogue", "describe",
    "GENERATORS_DIR", "EXP_ROOT", "PROMPTS_DIR", "REPO_ROOT", "VENV_PYTHON",
    "SHAPE_TOOLS_DIR", "TERRAIN_ASSETS", "BUILDING_TEXTURES", "LEAF_TEXTURES",
]
