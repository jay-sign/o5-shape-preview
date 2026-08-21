"""
Emit buildings/presets.py and buildings/facades.py as readable Python source,
distilled from the verified IR + topology analysis.  Generating them (rather than
typing them) keeps the numbers exactly what the original file contains.
"""
import os, sys, json, math, collections

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "python_api"))

from blendkit import ir as bkir

OUT = os.path.join(HERE, "..", "python_api", "out")
PKG = os.path.join(HERE, "..", "python_api", "buildings")

# Hand-written parts of facades.py, kept as plain text so they can be edited like
# normal source instead of as a list of string literals.  Only PANELS is generated.
FACADES_PROLOGUE = '''
"""
Facade panel geometry captured from the source file.

Each panel is one storey of one wall face.  The vertex coordinates are in the
panel's own local space; ``origin_offset`` is the source object's world
translation, which the original graph bakes in via Collection Info with
``transform_space='ORIGINAL'``.  ``world_verts()`` gives you the coordinates the
Geometry Nodes graph actually instances.

Panels are authored **lying flat in the XY plane**: local +X is the storey
direction and local Y is the panel width.  The graph's *Align Euler to Vector*
node stands them up by rotating +X onto +Z -- a -90 degree turn about +Y that
maps ``(x, y, z) -> (-z, y, x)`` -- so the panel's X extent becomes its height
and its Z extent becomes its (usually zero) thickness.

The captured panels sit about 4.1 units along their storey axis once the origin
offset is folded in, which is exactly what the graph's ``+4.9`` Z offset
cancels.  :meth:`Panel.normalized` undoes that pairing if you would rather work
from the origin with ``base_z=0``.

Nearly every panel is a single quad; ``f1`` is a 10-vertex recessed frame.
"""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class Panel:
    """One facade panel: local geometry plus the offset baked into it."""

    name: str
    verts: tuple[tuple[float, float, float], ...]
    faces: tuple[tuple[int, ...], ...]
    uvs: tuple[tuple[float, float], ...] = ()
    material: str | None = None
    origin_offset: tuple[float, float, float] = (0.0, 0.0, 0.0)

    def world_verts(self) -> list[tuple[float, float, float]]:
        """Local verts shifted by origin_offset, i.e. what the graph sees."""
        ox, oy, oz = self.origin_offset
        return [(x + ox, y + oy, z + oz) for x, y, z in self.verts]

    def bounds(self, world: bool = True):
        """Axis-aligned bounds as ((minx, maxx), (miny, maxy), (minz, maxz))."""
        vs = self.world_verts() if world else list(self.verts)
        return tuple((min(v[i] for v in vs), max(v[i] for v in vs))
                     for i in range(3))

    @property
    def storey_height(self) -> float:
        """Panel extent along its own long axis -- one storey in the output."""
        (x0, x1), _, _ = self.bounds(world=False)
        return x1 - x0

    @property
    def width(self) -> float:
        """Panel extent across the wall -- how much footprint one bay covers."""
        _, (y0, y1), _ = self.bounds(world=False)
        return y1 - y0

    def normalized(self, name: str | None = None) -> "Panel":
        """
        The same panel with its baked-in offset folded in and re-zeroed.

        The captured panels carry their source object's world translation, which
        puts them ~4.1 units up their storey axis and off-centre across it; the
        ``+4.9`` the original graph adds is what cancels that.  This returns an
        equivalent panel at the origin -- storey axis starting at ``x=0``, width
        centred on ``y=0`` -- so it builds correctly with ``base_z=0``.

        Z is left alone: it is the wall-normal direction after alignment, and
        keeping it puts the panel's front face on the placement plane.
        """
        vs = self.world_verts()
        x0 = min(v[0] for v in vs)
        ys = [v[1] for v in vs]
        cy = (min(ys) + max(ys)) / 2.0
        return Panel(
            name=name or f"{self.name}_norm",
            verts=tuple((x - x0, y - cy, z) for x, y, z in vs),
            faces=self.faces,
            uvs=self.uvs,
            material=self.material,
        )


PANELS: dict[str, Panel] = {}
'''

FACADES_EPILOGUE = '''
def get(name: str) -> Panel:
    """Look up a captured panel by name (f1 .. f28)."""
    try:
        return PANELS[name]
    except KeyError:
        raise KeyError(f'no captured panel {name!r}; have {sorted(PANELS)}') from None


def quad(width: float = 1.0, height: float = 1.0,
         material: str | None = None, name: str = 'quad') -> Panel:
    """
    A clean single-quad panel in the captured panels' authoring convention.

    Lies flat in the XY plane spanning ``x in [0, height]`` (the storey
    direction) and ``y in [-width/2, +width/2]``, wound so its normal comes out
    facing -X once the graph stands it up -- the same orientation the captured
    panels have.

    There is no baked-in origin offset, so it lands at ``z in [0, height]`` with
    ``base_z=0`` and composes predictably at any size.
    """
    hw = width / 2.0
    return Panel(
        name=name,
        verts=((0.0, -hw, 0.0), (height, -hw, 0.0),
               (0.0, hw, 0.0), (height, hw, 0.0)),
        faces=((0, 1, 3, 2),),
        uvs=((0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0)),
        material=material,
    )
'''

ir = bkir.read_ir(os.path.join(PKG, "data", "buildings_ir.json"))
raw = bkir.read_ir(os.path.join(OUT, "presets_raw.json"))
truth = bkir.read_ir(os.path.join(OUT, "ground_truth.json"))

tree_of_object = {b: rec["node_group"] for b, rec in truth.items()}
object_of_tree = {v: k for k, v in tree_of_object.items()}

# collection -> the single object inside it
member = {}
for cname, cspec in ir["collections"].items():
    objs = cspec.get("objects") or []
    if len(objs) == 1:
        member[cname] = objs[0]
    elif objs:
        member[cname] = objs[0]
        print(f"  NOTE {cname} holds {len(objs)} objects: {objs}")

# ---------------------------------------------------------------- sanity checks
issues = []
for tname, spec in raw.items():
    colls = {w["collection"] for w in spec["walls"]} | \
            {w["collection"] for w in spec["orphan_walls"]}
    if len(colls) != 1:
        issues.append(f"{tname}: {len(colls)} distinct collections {colls}")
    for w in spec["walls"] + spec["orphan_walls"]:
        if w["points"] != "Mesh Line":
            issues.append(f"{tname}: wall driven by {w['points']!r}, not 'Mesh Line'")
        if w["align_axis"] != "X" or w["align_vector"] != [0.0, 0.0, 1.0]:
            issues.append(f"{tname}: unexpected align {w['align_axis']} "
                          f"{w['align_vector']}")
        if abs(w["align_factor"] - 1.0) > 1e-6:
            issues.append(f"{tname}: align factor {w['align_factor']}")
        if w["scale"] != [1.0, 1.0, 1.0]:
            issues.append(f"{tname}: wall scale {w['scale']}")
        if abs(w["rotation"][0]) > 1e-6 or abs(w["rotation"][1]) > 1e-6:
            issues.append(f"{tname}: wall rotation not Z-only {w['rotation']}")
    ml = spec["mesh_lines"]["Mesh Line"]
    if ml["offset"] != [0.0, 0.0, 1.0] or ml["start"] != [0.0, 0.0, 0.0]:
        issues.append(f"{tname}: mesh line start/offset {ml['start']} {ml['offset']}")
    if ml["mode"] != "OFFSET" or ml["count_mode"] != "TOTAL":
        issues.append(f"{tname}: mesh line mode {ml['mode']}/{ml['count_mode']}")
    s = spec["slab"]
    if s["pre_rotation"] != [0.0, 0.0, 0.0]:
        issues.append(f"{tname}: slab pre-rotation {s['pre_rotation']}")
    if s["post_translation"] is not None:
        issues.append(f"{tname}: slab has a post Transform {s['post_translation']}")
    if spec["cube_verts"] != [2, 2, 2]:
        issues.append(f"{tname}: cube subdivision {spec['cube_verts']}")
print(f"sanity issues: {len(issues)}")
for i in issues[:20]:
    print("   ", i)

# distinct Z rotations used
rots = collections.Counter()
for spec in raw.values():
    for w in spec["walls"] + spec["orphan_walls"]:
        rots[round(math.degrees(w["rotation"][2]), 3)] += 1
print("wall Z rotations (deg):", dict(rots))

# ------------------------------------- join order (multi_input_sort_id per branch)
join_order = {}          # tree -> {source node name: sort_id}
for tname, tspec in ir["node_groups"].items():
    join = next(n["name"] for n in tspec["nodes"]
                if n["bl_idname"] == "GeometryNodeJoinGeometry")
    join_order[tname] = {l["from_node"]: l.get("multi_input_sort_id", 0)
                         for l in tspec["links"] if l["to_node"] == join}


def order_of(tname, node_name):
    """Join Geometry evaluates descending sort_id, so invert for a 0-based rank."""
    m = join_order[tname]
    ranked = sorted(m, key=lambda k: -m[k])
    return ranked.index(node_name) if node_name in ranked else len(ranked)


# ---------------------------------------------------------------- facades.py
facade_names = sorted((n for n in ir["objects"]
                       if n.startswith("f") and n[1:].isdigit()),
                      key=lambda n: int(n[1:]))

fl = FACADES_PROLOGUE.strip("\n").split("\n")
fl.append("")


def fmt_f(v):
    return repr(round(float(v), 7) + 0.0)


for name in facade_names:
    ospec = ir["objects"][name]
    m = ospec["mesh"]
    verts = m["vertices"]
    coords = [(verts[i], verts[i + 1], verts[i + 2])
              for i in range(0, len(verts), 3)]
    loops, totals = m["loops"], m["loop_totals"]
    faces, cur = [], 0
    for t in totals:
        faces.append(tuple(loops[cur:cur + t]))
        cur += t
    uv = []
    if m.get("uv_layers"):
        flat = list(m["uv_layers"].values())[0]
        uv = [(flat[i], flat[i + 1]) for i in range(0, len(flat), 2)]
    mats = [x["name"] for x in (m.get("materials") or []) if x]
    mat = mats[0] if mats else None
    off = ospec["matrix_world"]
    origin = (off[0][3], off[1][3], off[2][3])

    fl.append(f'PANELS["{name}"] = Panel(')
    fl.append(f'    name="{name}",')
    fl.append("    verts=(" + ", ".join(
        "(" + ", ".join(fmt_f(c) for c in v) + ")" for v in coords) + ",),")
    fl.append("    faces=(" + ", ".join(
        "(" + ", ".join(str(i) for i in f) + ")" for f in faces) + ",),")
    if uv:
        fl.append("    uvs=(" + ", ".join(
            "(" + ", ".join(fmt_f(c) for c in u) + ")" for u in uv) + ",),")
    fl.append(f'    material={mat!r},')
    fl.append("    origin_offset=(" + ", ".join(fmt_f(c) for c in origin) + "),")
    fl.append(")")
fl.append("")
fl.append("")
fl += FACADES_EPILOGUE.strip("\n").split("\n")
fl.append("")

with open(os.path.join(PKG, "facades.py"), "w", encoding="utf-8") as fh:
    fh.write("\n".join(fl))
print("wrote facades.py", os.path.getsize(os.path.join(PKG, "facades.py")) // 1024, "KiB")

# ---------------------------------------------------------------- presets.py
pl = ['"""',
      "The 29 building presets, distilled from the source file's node graphs.",
      "",
      "Each preset is the *semantic* content of one ``bN`` Geometry Nodes group: where",
      "its wall panels sit on a 1x1 grid, how they are turned, and the roof/floor slab",
      "block.  Everything the original graph hard-codes as node values lives here as",
      "plain data, so a preset can be read, edited, or replaced wholesale.",
      "",
      "Notes preserved from the original:",
      "",
      "* ``walls`` holds only the placements that actually reach Join Geometry.",
      "  ``orphan_walls`` holds authored-but-disconnected branches -- 17 of the 29",
      "  groups have two.  They are kept because dropping them silently would change",
      "  the vertex count if someone reconnects them, and because they record what the",
      "  author intended.",
      "* ``base_z`` (4.9) cancels the offset baked into the captured panel geometry.",
      "  With a clean panel from ``facades.quad()`` you want ``base_z=0``.",
      "* ``slab.points`` is ``None`` when the slab repeats once per floor, or an int",
      "  when the original pinned it to a fixed count (16 of the 29 groups pin it).",
      '"""',
      "",
      "from __future__ import annotations",
      "",
      "import math",
      "from dataclasses import dataclass, field",
      "",
      "#: Vertical spacing between storeys, from the Mesh Line offset.",
      "FLOOR_HEIGHT = 1.0",
      "",
      "#: Z offset applied to every wall branch by its Transform node.",
      "BASE_Z = 4.9",
      "",
      "",
      "@dataclass(frozen=True)",
      "class WallPlacement:",
      '    """One column of stacked facade panels."""',
      "",
      "    x: float",
      "    y: float",
      "    rotation_z: float = 0.0          # radians, about +Z",
      "    z: float = BASE_Z",
      "    order: int = 0                   # position in the original Join Geometry",
      "",
      "    @property",
      "    def rotation_z_deg(self) -> float:",
      "        return math.degrees(self.rotation_z)",
      "",
      "    @property",
      "    def translation(self) -> tuple[float, float, float]:",
      "        return (self.x, self.y, self.z)",
      "",
      "",
      "@dataclass(frozen=True)",
      "class SlabPlacement:",
      '    """The box that forms each floor plate / roof cap."""',
      "",
      "    size: tuple[float, float, float]",
      "    translation: tuple[float, float, float]",
      "    scale: tuple[float, float, float] = (1.0, 1.0, 1.0)",
      "    points: int | None = None        # None -> one per floor",
      "    material: str | None = None",
      "    order: int = 0",
      "",
      "    @property",
      "    def effective_size(self) -> tuple[float, float, float]:",
      '        """Cube size after the pre-instance Transform scale."""',
      "        return tuple(s * k for s, k in zip(self.size, self.scale))",
      "",
      "",
      "@dataclass(frozen=True)",
      "class BuildingPreset:",
      '    """A complete building recipe: panels, slab, and provenance."""',
      "",
      "    name: str                        # 'Building 1' -- as the original addon shows it",
      "    node_group: str                  # 'b1'          -- source node group",
      "    panel: str                       # 'f1'          -- captured facade panel",
      "    collection: str                  # 'fc1'         -- collection the graph reads",
      "    walls: tuple[WallPlacement, ...] = ()",
      "    orphan_walls: tuple[WallPlacement, ...] = ()",
      "    slab: SlabPlacement | None = None",
      "",
      "    @property",
      "    def index(self) -> int:",
      "        return int(self.name.split()[-1])",
      "",
      "    def footprint(self) -> tuple[tuple[float, float], tuple[float, float]]:",
      '        """(x range, y range) covered by the connected wall placements."""',
      "        if not self.walls:",
      "            return ((0.0, 0.0), (0.0, 0.0))",
      "        xs = [w.x for w in self.walls]",
      "        ys = [w.y for w in self.walls]",
      "        return ((min(xs), max(xs)), (min(ys), max(ys)))",
      "",
      "    def counts(self, floors: int, panel_verts: int, panel_faces: int):",
      '        """Predicted (verts, faces) of the realized mesh -- validated to match."""',
      "        slab_n = floors if (self.slab is None or self.slab.points is None) \\",
      "            else self.slab.points",
      "        v = panel_verts * floors * len(self.walls) + 8 * slab_n",
      "        f = panel_faces * floors * len(self.walls) + 6 * slab_n",
      "        return v, f",
      "",
      "",
      "PRESETS: dict[str, BuildingPreset] = {}",
      ""]


def wp(w, tname):
    return (f"WallPlacement({fmt_f(w['translation'][0])}, "
            f"{fmt_f(w['translation'][1])}, "
            f"{fmt_f(w['rotation'][2])}, {fmt_f(w['translation'][2])}, "
            f"{order_of(tname, w['xf'] or w['iop'])})")


for tname in sorted(raw, key=lambda n: int(n[1:])):
    spec = raw[tname]
    oname = object_of_tree.get(tname)
    if oname is None:
        print(f"  skipping {tname}: no Building object uses it")
        continue
    coll = (spec["walls"] + spec["orphan_walls"])[0]["collection"]
    panel = member.get(coll, coll.replace("fc", "f"))
    s = spec["slab"]
    slab_pts = None if s["points"] == "Mesh Line" else \
        spec["mesh_lines"][s["points"]]["count"]

    pl.append(f'PRESETS["{oname}"] = BuildingPreset(')
    pl.append(f'    name="{oname}",')
    pl.append(f'    node_group="{tname}",')
    pl.append(f'    panel="{panel}",')
    pl.append(f'    collection="{coll}",')
    pl.append("    walls=(")
    for w in sorted(spec["walls"], key=lambda w: order_of(tname, w["xf"] or w["iop"])):
        pl.append(f"        {wp(w, tname)},")
    pl.append("    ),")
    if spec["orphan_walls"]:
        pl.append("    orphan_walls=(")
        for w in spec["orphan_walls"]:
            pl.append(f"        {wp(w, tname)},")
        pl.append("    ),")
    pl.append("    slab=SlabPlacement(")
    pl.append("        size=(" + ", ".join(fmt_f(c) for c in spec["cube_size"]) + "),")
    pl.append("        translation=(" +
              ", ".join(fmt_f(c) for c in s["pre_translation"]) + "),")
    pl.append("        scale=(" + ", ".join(fmt_f(c) for c in s["pre_scale"]) + "),")
    pl.append(f"        points={slab_pts!r},")
    pl.append(f"        material={spec['slab_material']!r},")
    pl.append(f"        order={order_of(tname, s['iop'])},")
    pl.append("    ),")
    pl.append(")")

pl += ["",
       "",
       "#: Presets in the order the original addon's dropdown lists them.",
       "PRESET_ORDER = tuple(sorted(PRESETS, key=lambda n: PRESETS[n].index))",
       "",
       "#: node group name -> preset, for cross-referencing the source file.",
       "BY_NODE_GROUP = {p.node_group: p for p in PRESETS.values()}",
       "",
       "",
       "def get(name_or_index) -> BuildingPreset:",
       '    """',
       "    Look up a preset by display name ('Building 7'), bare index (7), or node",
       "    group name ('b7').",
       '    """',
       "    if isinstance(name_or_index, BuildingPreset):",
       "        return name_or_index",
       "    if isinstance(name_or_index, int):",
       "        key = f'Building {name_or_index}'",
       "        if key not in PRESETS:",
       "            raise KeyError(f'no preset #{name_or_index}; "
       "1..{len(PRESETS)} minus gaps')",
       "        return PRESETS[key]",
       "    if name_or_index in PRESETS:",
       "        return PRESETS[name_or_index]",
       "    if name_or_index in BY_NODE_GROUP:",
       "        return BY_NODE_GROUP[name_or_index]",
       "    raise KeyError(f'unknown preset {name_or_index!r}; "
       "try one of {list(PRESET_ORDER)}')",
       ""]

with open(os.path.join(PKG, "presets.py"), "w", encoding="utf-8") as fh:
    fh.write("\n".join(pl))
print("wrote presets.py", os.path.getsize(os.path.join(PKG, "presets.py")) // 1024, "KiB")

# ---------------------------------------------------------------- material_specs.py
ROLE_BY_TARGET = {
    ("Hue Saturation Value", "Color"): "base_color",
    ("Principled BSDF", "Base Color"): "base_color",
    ("Principled BSDF", "Roughness"): "roughness",
    ("Principled BSDF", "Metallic"): "metallic",
    ("Principled BSDF", "Alpha"): "opacity",
    ("Normal Map", "Color"): "normal",
    ("Color Ramp", "Fac"): "ramp",
}
ROLE_BY_SUFFIX = [
    ("_basecolor", "base_color"), ("_roughness", "roughness"),
    ("_normal", "normal"), ("_ambientocclusion", "ambient_occlusion"),
    ("_height", "height"), ("_metallic", "metallic"),
    ("_opacity", "opacity"), ("_specular", "specular"),
]

mspecs = {}
for mname, m in ir["materials"].items():
    t = m.get("node_tree")
    if not t:
        continue
    nodes = {n["name"]: n for n in t["nodes"]}
    if "Principled BSDF" not in nodes:
        continue                                     # 'Dots Stroke' etc.
    out_links = collections.defaultdict(list)
    for l in t["links"]:
        out_links[l["from_node"]].append((l["to_node"], l["to_socket"]))

    textures, unused = {}, {}
    for n in t["nodes"]:
        if n["bl_idname"] != "ShaderNodeTexImage":
            continue
        img = n["properties"].get("image")
        if not img:
            continue
        iname = img["name"]
        role = None
        for tgt in out_links.get(n["name"], []):
            role = ROLE_BY_TARGET.get(tgt)
            if role:
                break
        if role is None:
            low = iname.lower()
            for suf, r in ROLE_BY_SUFFIX:
                if suf in low:
                    role = r
                    break
            (unused if role else unused)[role or iname] = iname
        else:
            textures[role] = iname

    mp = nodes.get("Mapping")
    hs = nodes.get("Hue Saturation Value")

    def isock(node, sname, default=None):
        if not node:
            return default
        for s in node["inputs"]:
            if s["name"] == sname:
                return s["default_value"]
        return default

    nm = nodes.get("Normal Map")
    mspecs[mname] = {
        "textures": textures,
        "unused_textures": unused,
        "mapping_scale": isock(mp, "Scale", [1.0, 1.0, 1.0]),
        "mapping_location": isock(mp, "Location", [0.0, 0.0, 0.0]),
        "mapping_rotation": isock(mp, "Rotation", [0.0, 0.0, 0.0]),
        "hue": isock(hs, "Hue", 0.5),
        "saturation": isock(hs, "Saturation", 1.0),
        "value": isock(hs, "Value", 1.0),
        "normal_strength": isock(nm, "Strength", 1.0),
        "roughness": isock(nodes.get("Principled BSDF"), "Roughness", 0.5),
        "metallic": isock(nodes.get("Principled BSDF"), "Metallic", 0.0),
    }

ml_ = ['"""',
       "Per-material settings captured from the source file.",
       "",
       "Every facade material in the original is the same graph -- UV -> Mapping ->",
       "Image Texture(s) -> Hue/Saturation -> Principled BSDF, with a Normal Map branch",
       "-- so only the knobs differ.  ``materials.FacadeMaterial`` rebuilds that graph",
       "from one of these specs.",
       "",
       "``textures`` maps a role to the image datablock name in the original.  The pixel",
       "data is not included (it is hundreds of MB of packed photographs); see",
       "``materials.build`` for how missing images are substituted.",
       '"""',
       "",
       "from __future__ import annotations",
       "",
       "MATERIAL_SPECS: dict[str, dict] = {"]
for mname in sorted(mspecs):
    s = mspecs[mname]
    ml_.append(f"    {mname!r}: {{")
    ml_.append(f"        'textures': {s['textures']!r},")
    if s["unused_textures"]:
        ml_.append(f"        'unused_textures': {s['unused_textures']!r},")
    for k in ("mapping_scale", "mapping_location", "mapping_rotation"):
        ml_.append(f"        {k!r}: {[round(float(x), 7) for x in s[k]]!r},")
    for k in ("hue", "saturation", "value", "normal_strength",
              "roughness", "metallic"):
        ml_.append(f"        {k!r}: {round(float(s[k]), 9)!r},")
    ml_.append("    },")
ml_.append("}")
ml_.append("")
with open(os.path.join(PKG, "material_specs.py"), "w", encoding="utf-8") as fh:
    fh.write("\n".join(ml_))
print("wrote material_specs.py",
      os.path.getsize(os.path.join(PKG, "material_specs.py")) // 1024, "KiB",
      f"({len(mspecs)} materials)")
roles = collections.Counter()
for s in mspecs.values():
    for r in s["textures"]:
        roles[r] += 1
print("  texture roles used:", dict(roles))
print("  unused texture count:",
      sum(len(s["unused_textures"]) for s in mspecs.values()))


# ---------------------------------------------------------------- summary
print()
print(f"{'preset':<13} {'ng':<5} {'panel':<6} {'walls':<6} {'orph':<5} "
      f"{'slab_pts':<9} slab_mat")
for tname in sorted(raw, key=lambda n: int(n[1:])):
    oname = object_of_tree.get(tname)
    if not oname:
        continue
    spec = raw[tname]
    coll = (spec["walls"] + spec["orphan_walls"])[0]["collection"]
    s = spec["slab"]
    slab_pts = "floors" if s["points"] == "Mesh Line" else \
        str(spec["mesh_lines"][s["points"]]["count"])
    print(f"{oname:<13} {tname:<5} {member.get(coll,'?'):<6} "
          f"{len(spec['walls']):<6} {len(spec['orphan_walls']):<5} {slab_pts:<9} "
          f"{spec['slab_material']}")

unused = sorted(set(ir["collections"]) -
                {(raw[t]['walls'] + raw[t]['orphan_walls'])[0]['collection']
                 for t in raw}, key=lambda n: n)
print("\ncollections never referenced by a tree:", unused)
print("node groups with no Building object:",
      sorted(set(raw) - set(object_of_tree), key=lambda n: int(n[1:])))
