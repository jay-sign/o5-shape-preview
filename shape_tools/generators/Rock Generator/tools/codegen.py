"""Turn a JSON IR (from dump_nodetree.py) into standalone Python spec modules.

Usage:
    python codegen.py <ir.json> <out_dir> [--trees A,B] [--materials X,Y]

Each tree becomes ``<out_dir>/_<slug>.py`` holding a single ``SPEC`` dict, plus
an ``__init__.py`` exposing ``TREES`` / ``MATERIALS`` registries. The generated
files import nothing from Blender and nothing from the original .blend — they
are pure data, consumed by ``blendnodes.runtime.build_tree``.

Emitting data rather than imperative ``nodes.new(...)`` calls keeps the output
diffable, lets the runtime own all the version-compat logic in one place, and
means a Blender API change needs fixing once, not in every generated file.
"""

import json
import os
import re
import sys

# Keys carried through to the spec. Cosmetic keys are kept because node layout
# is genuinely useful when a human opens the rebuilt tree.
NODE_KEYS = ("name", "bl_idname", "label", "location", "width", "hide", "mute",
             "parent", "use_custom_color", "color", "props", "inputs",
             "outputs", "node_group", "color_ramp", "curve_mapping",
             "paired_output", "item_collections")

SOCKET_KEYS = ("index", "identifier", "name", "bl_idname", "type",
               "default_value", "enabled", "hide", "hide_value",
               "is_multi_input")

LINK_KEYS = ("from_node", "from_socket", "from_socket_name", "from_index",
             "to_node", "to_socket", "to_socket_name", "to_index", "is_muted")

# Node props that are pointers into runtime-only collections, or that the
# runtime restores from dedicated top-level spec keys instead.
DROP_PROPS = {"active_item", "active_index", "inspection_index", "node_tree",
              "paired_output", "hide", "mute"}

# Group I/O nodes mirror their sockets from the tree interface; their own
# stored defaults are never read, so carrying them is pure noise.
_IFACE_MIRROR_NODES = {"NodeGroupInput", "NodeGroupOutput"}


def slug(name):
    s = re.sub(r"[^0-9a-zA-Z]+", "_", name).strip("_").lower()
    return s or "tree"


def _inlineable(val):
    """True for scalars and short numeric vectors — things that fit on a line."""
    if isinstance(val, (bool, int, float, str)) or val is None:
        return True
    if isinstance(val, list) and len(val) <= 4:
        return all(isinstance(v, (int, float, bool)) for v in val)
    return False


def fmt(val, indent=0):
    """Render a JSON-ish value as compact, deterministic Python source."""
    pad = " " * indent
    if isinstance(val, bool) or val is None:
        return repr(val)
    if isinstance(val, float):
        # repr() round-trips exactly; trim the common integral case.
        if val == int(val) and abs(val) < 1e16:
            return f"{int(val)}.0"
        return repr(val)
    if isinstance(val, int):
        return repr(val)
    if isinstance(val, str):
        return repr(val)
    if isinstance(val, list):
        if not val:
            return "[]"
        # Keep short numeric vectors on one line.
        if all(isinstance(v, (int, float, bool)) for v in val) and len(val) <= 4:
            return "[" + ", ".join(fmt(v) for v in val) + "]"
        inner = ",\n".join(pad + "  " + fmt(v, indent + 2) for v in val)
        return "[\n" + inner + ",\n" + pad + "]"
    if isinstance(val, dict):
        if not val:
            return "{}"
        # Single-line form for leaf dicts: keeps per-socket and per-link rows
        # to one line each, which is what makes these files readable at all.
        if all(_inlineable(v) for v in val.values()):
            one = "{" + ", ".join(f"{k!r}: {fmt(v)}"
                                  for k, v in val.items()) + "}"
            if len(one) + indent <= 200:
                return one
        inner = ",\n".join(f"{pad}  {k!r}: {fmt(v, indent + 2)}"
                           for k, v in val.items())
        return "{\n" + inner + ",\n" + pad + "}"
    raise TypeError(f"cannot format {type(val)}")


# Interface fields whose value is almost always the type default; carrying them
# would triple the size of every generated file for no behavioural gain.
IFACE_DEFAULTS = {
    "description": "",
    "parent": None,
    "hide_value": False,
    "hide_in_modifier": False,
    "force_non_field": False,
    "default_attribute_name": "",
    "attribute_domain": "POINT",
    "default_input": "VALUE",
    "structure_type": "AUTO",
    "layer_selection_field": False,
    "subtype": "NONE",
    "dimensions": None,
    "default_closed": False,
}

# Sentinels Blender uses for "unbounded"; restoring them is a no-op.
_UNBOUNDED = (3.4028234663852886e+38, -3.4028234663852886e+38,
              2147483647, -2147483648, 2147483648)


def clean_interface(items):
    out = []
    for it in items:
        d = {}
        for k, v in it.items():
            if k in IFACE_DEFAULTS and v == IFACE_DEFAULTS[k]:
                continue
            if k in ("min_value", "max_value") and v in _UNBOUNDED:
                continue
            if v is None and k not in ("default_value",):
                continue
            d[k] = v
        out.append(d)
    return out


def clean_socket(s):
    d = {k: s[k] for k in SOCKET_KEYS if k in s}
    # Only defaults matter for rebuilding; drop redundant flags at defaults.
    if d.get("enabled") is True:
        d.pop("enabled")
    if d.get("hide") is False:
        d.pop("hide")
    if d.get("hide_value") is False:
        d.pop("hide_value")
    if d.get("is_multi_input") is False:
        d.pop("is_multi_input")
    if d.get("default_value") is None:
        d.pop("default_value", None)
    return d


def clean_node(n):
    d = {}
    for k in NODE_KEYS:
        if k not in n or n[k] is None:
            continue
        d[k] = n[k]
    if d.get("props"):
        d["props"] = {k: v for k, v in d["props"].items()
                      if k not in DROP_PROPS}
        if not d["props"]:
            d.pop("props")
    d["inputs"] = [clean_socket(s) for s in n.get("inputs", [])]
    d["outputs"] = [clean_socket(s) for s in n.get("outputs", [])]
    if n["bl_idname"] in _IFACE_MIRROR_NODES:
        d["inputs"], d["outputs"] = [], []
    # Drop sockets that carry nothing worth restoring.
    d["inputs"] = [s for s in d["inputs"] if len(s) > 5 or "default_value" in s]
    d["outputs"] = [s for s in d["outputs"] if "default_value" in s]
    if not d["outputs"]:
        d.pop("outputs")
    if not d["inputs"]:
        d.pop("inputs")
    if d.get("label") == "":
        d.pop("label")
    if d.get("use_custom_color") is False:
        d.pop("use_custom_color")
        d.pop("color", None)
    if d.get("hide") is False:
        d.pop("hide")
    if d.get("mute") is False:
        d.pop("mute")
    return d


def clean_tree(t):
    return {
        "name": t["name"],
        "bl_idname": t["bl_idname"],
        "interface": clean_interface(t.get("interface") or []),
        "nodes": [clean_node(n) for n in t["nodes"]],
        "links": [{k: l[k] for k in LINK_KEYS if k in l and
                   not (k == "is_muted" and l[k] is False)}
                  for l in t["links"]],
    }


HEADER = '''"""Auto-generated node-tree spec — do not edit by hand.

source blend : {source}
tree         : {tree!r} [{kind}]
nodes/links  : {nnodes} / {nlinks}
generated by : tools/codegen.py

Consumed by ``blendnodes.runtime.build_tree``. Pure data: no bpy import, no
dependency on the original .blend.
"""

SPEC = '''


def emit_tree(tree, out_dir, source, prefix="_"):
    spec = clean_tree(tree)
    fname = f"{prefix}{slug(tree['name'])}.py"
    body = HEADER.format(source=source, tree=tree["name"],
                         kind=tree["bl_idname"], nnodes=len(spec["nodes"]),
                         nlinks=len(spec["links"]))
    body += fmt(spec) + "\n"
    with open(os.path.join(out_dir, fname), "w", encoding="utf-8") as fh:
        fh.write(body)
    return fname, spec


MAT_HEADER = '''"""Auto-generated material spec — do not edit by hand.

source blend : {source}
material     : {mat!r}
nodes/links  : {nnodes} / {nlinks}
generated by : tools/codegen.py

Consumed by ``blendnodes.runtime.build_material``.
"""

SPEC = '''


def emit_material(mat, out_dir, source, prefix="mat_"):
    spec = {"name": mat["name"], "props": {}, "node_tree": None}
    # Only keep simple, safely-assignable material settings.
    keep = ("diffuse_color", "metallic", "roughness", "blend_method",
            "use_backface_culling", "displacement_method", "pass_index",
            "surface_render_method", "use_transparent_shadow",
            "use_raytrace_refraction", "thickness_mode")
    for k in keep:
        if k in (mat.get("props") or {}):
            spec["props"][k] = mat["props"][k]
    if mat.get("node_tree"):
        spec["node_tree"] = clean_tree(mat["node_tree"])
    nn = len(spec["node_tree"]["nodes"]) if spec["node_tree"] else 0
    nl = len(spec["node_tree"]["links"]) if spec["node_tree"] else 0
    fname = f"{prefix}{slug(mat['name'])}.py"
    body = MAT_HEADER.format(source=source, mat=mat["name"], nnodes=nn, nlinks=nl)
    body += fmt(spec) + "\n"
    with open(os.path.join(out_dir, fname), "w", encoding="utf-8") as fh:
        fh.write(body)
    return fname, spec


SCENE_HEADER = '''"""Auto-generated scene render-state spec — do not edit by hand.

source blend : {source}
scenes       : {names}
generated by : tools/codegen.py

Consumed by ``blendnodes.runtime.apply_scene``. Needed because a Render Layers
node derives its output sockets from the render engine and the view layer's
enabled passes, so the compositor cannot be rebuilt without this.
"""

SCENES = '''


def emit_scenes(scenes, out_dir, source, fname="_scenes.py"):
    specs = []
    for sc in scenes:
        d = {k: sc[k] for k in ("name", "frame_start", "frame_end", "world",
                                "render", "cycles", "eevee", "view_layers",
                                "compositor_group")
             if sc.get(k) is not None}
        specs.append(d)
    body = SCENE_HEADER.format(source=source,
                               names=", ".join(s["name"] for s in specs))
    body += fmt(specs) + "\n"
    with open(os.path.join(out_dir, fname), "w", encoding="utf-8") as fh:
        fh.write(body)
    return fname, specs


INIT = '''"""Generated specs for every node tree lifted out of the source .blend.

TREES     : tree name -> SPEC dict (node groups)
MATERIALS : material name -> SPEC dict
SCENES    : list of scene render-state specs
IMAGES    : list of image specs, empty unless export_images.py was run

Both registries are what ``blendnodes.runtime`` walks to satisfy Group node
references recursively, so a caller only ever has to ask for the top-level
tree they actually want.
"""

{imports}
from ._scenes import SCENES

# Images are a separate stage (tools/export_images.py) because they carry pixel
# data rather than graph structure, and plenty of workflows have none. Import
# tolerantly so a package without them still works.
try:
    from ._images import IMAGES
except ImportError:
    IMAGES = []

TREES = {{
{trees}
}}

MATERIALS = {{
{mats}
}}

__all__ = ["TREES", "MATERIALS", "SCENES", "IMAGES"]
'''


def main():
    argv = sys.argv[1:]
    ir_path, out_dir = argv[0], argv[1]

    only_trees = None
    only_mats = None
    if "--trees" in argv:
        only_trees = set(argv[argv.index("--trees") + 1].split(","))
    if "--materials" in argv:
        only_mats = set(argv[argv.index("--materials") + 1].split(","))

    ir = json.load(open(ir_path, encoding="utf-8"))
    os.makedirs(out_dir, exist_ok=True)
    source = os.path.basename(ir.get("source", "?"))

    imports, tree_entries, mat_entries = [], [], []

    for t in ir["node_groups"]:
        if only_trees is not None and t["name"] not in only_trees:
            continue
        fname, spec = emit_tree(t, out_dir, source)
        mod = fname[:-3]
        alias = f"_t_{slug(t['name'])}"
        imports.append(f"from . import {mod} as {alias}")
        tree_entries.append(f"    {t['name']!r}: {alias}.SPEC,")
        print(f"  tree     {t['name']!r:26s} -> {fname} "
              f"({len(spec['nodes'])} nodes)")

    for m in ir["materials"]:
        if only_mats is not None and m["name"] not in only_mats:
            continue
        fname, spec = emit_material(m, out_dir, source)
        mod = fname[:-3]
        alias = f"_m_{slug(m['name'])}"
        imports.append(f"from . import {mod} as {alias}")
        mat_entries.append(f"    {m['name']!r}: {alias}.SPEC,")
        nn = len(spec["node_tree"]["nodes"]) if spec["node_tree"] else 0
        print(f"  material {m['name']!r:26s} -> {fname} ({nn} nodes)")

    fname, scene_specs = emit_scenes(ir.get("scenes") or [], out_dir, source)
    print(f"  scenes   {len(scene_specs)} -> {fname}")

    with open(os.path.join(out_dir, "__init__.py"), "w", encoding="utf-8") as fh:
        fh.write(INIT.format(imports="\n".join(imports),
                             trees="\n".join(tree_entries),
                             mats="\n".join(mat_entries)))
    print(f"\nwrote {out_dir}/__init__.py")


if __name__ == "__main__":
    main()
