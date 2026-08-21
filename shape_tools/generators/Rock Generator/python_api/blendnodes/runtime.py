"""Generic node-tree builder: declarative spec -> live Blender node tree.

This module is deliberately project-agnostic. Together with
``tools/dump_nodetree.py`` (which produces the JSON IR) and
``tools/codegen.py`` (which turns the IR into ``SPEC`` dicts), it forms a
round-trip pipeline that can lift *any* .blend node-based workflow into
standalone Python.

The build order below is not arbitrary — it encodes the constraints Blender
imposes:

1. interface before nodes      -- Group Input/Output sockets derive from it
2. zone pairing before items   -- items live on the paired output node
3. props before socket values  -- setting ``data_type`` rebuilds the socket list
4. dependencies before groups  -- a Group node needs its tree to exist
5. links last                  -- every socket must be in its final shape

Sockets are addressed by *index*, never by name: a Math node has three inputs
all called "Value", so names cannot round-trip a graph.
"""

from __future__ import annotations

import bpy

# ---------------------------------------------------------------------------
# datablock reference resolution
# ---------------------------------------------------------------------------

# Maps the RNA type recorded in a {"__ref__": ...} stub to the bpy.data
# collection it should be looked up in.
_ID_COLLECTIONS = {
    "Material": "materials",
    "Object": "objects",
    "Collection": "collections",
    "Image": "images",
    "Texture": "textures",
    "World": "worlds",
    "Scene": "scenes",
    "Mesh": "meshes",
    "GeometryNodeTree": "node_groups",
    "ShaderNodeTree": "node_groups",
    "CompositorNodeTree": "node_groups",
    "NodeTree": "node_groups",
}


class BuildReport:
    """Collects everything that could not be reproduced verbatim."""

    def __init__(self):
        self.skipped_props: list[str] = []
        self.missing_refs: list[str] = []
        self.failed_links: list[str] = []
        self.notes: list[str] = []

    def __bool__(self):
        return bool(self.skipped_props or self.missing_refs
                    or self.failed_links or self.notes)

    def summary(self) -> str:
        lines = []
        for title, items in (("skipped props", self.skipped_props),
                             ("missing refs", self.missing_refs),
                             ("failed links", self.failed_links),
                             ("notes", self.notes)):
            if items:
                lines.append(f"  {title} ({len(items)}):")
                lines += [f"    - {i}" for i in items]
        return "\n".join(lines) or "  clean"


def is_ref(val) -> bool:
    return isinstance(val, dict) and "__ref__" in val


def resolve_ref(val, report: BuildReport):
    """Turn a {"__ref__": type, "name": n} stub into a real datablock."""
    kind, name = val["__ref__"], val["name"]
    coll_name = _ID_COLLECTIONS.get(kind)
    if coll_name is None:
        # Not an ID datablock (RepeatItem, NodeGeometryViewerItem, ...).
        return None, False
    coll = getattr(bpy.data, coll_name, None)
    if coll is None:
        return None, False
    got = coll.get(name)
    if got is None:
        report.missing_refs.append(f"{kind} {name!r} not found")
        return None, False
    return got, True


def resolve_socket(sockets, index, identifier, where, report: BuildReport,
                   name=None):
    """Find a socket by index, self-healing when the layout has shifted.

    Index is the primary key because names are not unique (a Math node has
    three inputs all called "Value"). But some nodes derive their socket list
    from state outside the node tree: ``Render Layers`` grows a "Noisy Image"
    output only when the scene enables denoising, which shifts every later
    socket by one. On those nodes a stored index points at the wrong socket.

    The rescue requires identifier *and* name to agree, which is deliberately
    strict. Group nodes mirror the tree interface, and rebuilding an interface
    assigns fresh identifiers, so a stale ``Socket_5`` can easily collide with
    an unrelated socket. Demanding the name match too makes that collision a
    non-match, and the reliable index is used instead.
    """
    sockets = list(sockets)
    n = len(sockets)

    def matches(sock):
        return ((not identifier or sock.identifier == identifier)
                and (name is None or sock.name == name))

    if 0 <= index < n and matches(sockets[index]):
        return sockets[index]

    if identifier and name is not None:
        found = [s for s in sockets if matches(s)]
        if len(found) == 1:
            if where:
                report.notes.append(
                    f"{where}: {name!r} moved index {index} -> "
                    f"{sockets.index(found[0])} (socket layout shifted)")
            return found[0]

    if 0 <= index < n:
        # No confident rescue (commonly a regenerated group-interface
        # identifier); the stored index remains the best available key.
        return sockets[index]
    return None


# ---------------------------------------------------------------------------
# interface
# ---------------------------------------------------------------------------

_IFACE_SIMPLE = ("default_value", "min_value", "max_value", "subtype",
                 "default_attribute_name", "attribute_domain",
                 "description", "hide_value", "hide_in_modifier",
                 "force_non_field", "default_input", "structure_type",
                 "dimensions")


def build_interface(tree, spec, report: BuildReport):
    iface = getattr(tree, "interface", None)
    if iface is None or not spec.get("interface"):
        return
    iface.clear()

    panels: dict[str, object] = {}
    items = sorted(spec["interface"], key=lambda i: i.get("index", 0))

    # Panels first so sockets can parent into them.
    for it in items:
        if it["item_type"] != "PANEL":
            continue
        try:
            p = iface.new_panel(
                it["name"], description=it.get("description", "") or "",
                default_closed=bool(it.get("default_closed")))
            panels[it["name"]] = p
        except Exception as exc:
            report.skipped_props.append(f"panel {it['name']!r}: {exc}")

    for it in items:
        if it["item_type"] != "SOCKET":
            continue
        parent = panels.get(it.get("parent")) if it.get("parent") else None
        try:
            sock = iface.new_socket(
                it["name"], in_out=it["in_out"],
                socket_type=it["socket_type"],
                **({"parent": parent} if parent is not None else {}))
        except Exception as exc:
            report.skipped_props.append(
                f"interface socket {it['name']!r}: {exc}")
            continue
        for attr in _IFACE_SIMPLE:
            if attr not in it or it[attr] is None:
                continue
            val = it[attr]
            if is_ref(val):
                val, ok = resolve_ref(val, report)
                if not ok:
                    continue
            try:
                setattr(sock, attr, val)
            except Exception as exc:
                report.skipped_props.append(
                    f"iface {it['name']}.{attr}: {exc}")


# ---------------------------------------------------------------------------
# nodes
# ---------------------------------------------------------------------------

# Props we set through dedicated code paths, or that must never be assigned.
_PROP_BLOCKLIST = {
    "node_tree",            # handled via node_group
    "paired_output",        # handled via zone pairing
    "active_item",          # pointer into a runtime item collection
    "active_index",
    "inspection_index",
    "is_active_output",     # set last, see build_nodes
}

_ZONE_ITEM_ATTRS = ("repeat_items", "state_items", "generation_items",
                    "input_items", "main_items", "index_switch_items",
                    "enum_items", "bake_items", "capture_items",
                    "viewer_items")   # informational only; discovery is by RNA


def _set_props(node, props, report: BuildReport):
    for key, val in props.items():
        if key in _PROP_BLOCKLIST:
            continue
        if is_ref(val):
            val, ok = resolve_ref(val, report)
            if not ok:
                continue
        try:
            setattr(node, key, val)
        except Exception as exc:
            report.skipped_props.append(
                f"{node.name}.{key} = {val!r}: {exc}")


def _apply_color_ramp(node, spec, report: BuildReport):
    ramp = node.color_ramp
    for attr in ("color_mode", "interpolation", "hue_interpolation"):
        if spec.get(attr):
            try:
                setattr(ramp, attr, spec[attr])
            except Exception as exc:
                report.skipped_props.append(f"{node.name}.ramp.{attr}: {exc}")
    els = spec.get("elements", [])
    # A fresh ramp starts with exactly two stops.
    while len(ramp.elements) > max(len(els), 1):
        ramp.elements.remove(ramp.elements[-1])
    while len(ramp.elements) < len(els):
        ramp.elements.new(els[len(ramp.elements)]["position"])
    for el, es in zip(ramp.elements, els):
        try:
            el.position = es["position"]
            el.color = es["color"]
        except Exception as exc:
            report.skipped_props.append(f"{node.name}.ramp element: {exc}")


def _apply_curve_mapping(node, spec, report: BuildReport):
    m = node.mapping
    for attr in ("extend", "tone", "use_clip", "clip_min_x", "clip_min_y",
                 "clip_max_x", "clip_max_y"):
        if spec.get(attr) is not None:
            try:
                setattr(m, attr, spec[attr])
            except Exception:
                pass
    for attr in ("black_level", "white_level"):
        if spec.get(attr):
            try:
                setattr(m, attr, spec[attr])
            except Exception:
                pass

    for curve, cs in zip(m.curves, spec.get("curves", [])):
        pts = cs.get("points", [])
        # Curves start with two points; add/remove to match, then place.
        while len(curve.points) > max(len(pts), 2):
            try:
                curve.points.remove(curve.points[-1])
            except Exception:
                break
        while len(curve.points) < len(pts):
            curve.points.new(0.5, 0.5)
        for p, ps in zip(curve.points, pts):
            try:
                p.location = ps["location"]
                p.handle_type = ps["handle_type"]
            except Exception as exc:
                report.skipped_props.append(f"{node.name}.curve pt: {exc}")
    try:
        m.update()
    except Exception:
        pass


_ITEM_CTOR_FIELDS = ("name", "socket_type", "data_type")

# Scene sub-settings whose RNA update callback pokes the UI. Assigning them
# headless raises inside the Cycles addon, so leave them alone; they are
# viewport-preview state and have no effect on a render or on geometry.
_UI_ONLY_SCENE_PROPS = {"preview_pause", "preview_samples", "use_preview_denoising"}


def _item_signature(coll):
    """Identify a collection's items by their constructor-relevant fields."""
    out = []
    for it in coll:
        out.append(tuple(str(getattr(it, f, None)) for f in _ITEM_CTOR_FIELDS))
    return out


def _spec_signature(items):
    return [tuple(str(it.get(f)) if it.get(f) is not None else "None"
                  for f in _ITEM_CTOR_FIELDS) for it in items]


def _new_item(coll, spec):
    """Create one item, probing the collection's ``new()`` signature.

    Blender's item collections disagree on arity: ``repeat_items.new`` and
    ``viewer_items.new`` take ``(socket_type, name)``, ``capture_items.new``
    takes ``(data_type, name)``, ``enum_items.new`` takes ``(name,)`` and
    ``index_switch_items.new`` takes nothing. Probing keeps this working for
    collections that do not exist yet rather than encoding a lookup table.
    """
    name = spec.get("name", "Item")
    stype = spec.get("socket_type")
    dtype = spec.get("data_type")
    candidates = []
    if stype:
        candidates.append((stype, name))
    if dtype:
        candidates.append((dtype, name))
    candidates += [(name,), ()]

    last = None
    for args in candidates:
        try:
            return coll.new(*args), None
        except Exception as exc:      # wrong arity or wrong enum for this coll
            last = exc
    return None, last


def _apply_item_collections(node, collections, report: BuildReport):
    """Replay a node's declared item lists.

    These *define* the node's variable sockets (zone items, Index/Menu Switch
    entries, Bake and Capture Attribute items, Viewer items, File Output
    slots), so this must run before any socket default or link is applied.
    """
    for attr, items in collections.items():
        coll = getattr(node, attr, None)
        if coll is None or not hasattr(coll, "__len__"):
            continue
        # Skip collections that already match: some are read-only, and a
        # needless clear() would only produce a spurious skip report.
        if _item_signature(coll) == _spec_signature(items):
            _set_item_props(coll, items)
            continue
        try:
            coll.clear()
        except Exception:
            # Not clearable in bulk; drop extras individually.
            try:
                while len(coll):
                    coll.remove(coll[-1])
            except Exception:
                report.skipped_props.append(
                    f"{node.name}.{attr}: not rebuildable "
                    f"(has {len(coll)}, want {len(items)})")
                continue
        for it in items:
            _, exc = _new_item(coll, it)
            if exc is not None:
                report.skipped_props.append(
                    f"{node.name}.{attr}.new({it.get('name')!r}): {exc}")
        _set_item_props(coll, items)


def _set_item_props(coll, items):
    """Apply per-item settings (domain, data_type, value, ...) after creation."""
    for item, spec in zip(coll, items):
        for key, val in spec.items():
            if key == "name":
                continue      # set at construction; renaming can collide
            try:
                setattr(item, key, val)
            except Exception:
                pass          # read-only for this item type, or already correct


def _set_socket_defaults(node, sock_specs, sockets, report: BuildReport,
                         which: str):
    for ss in sock_specs:
        idx = ss["index"]
        sock = resolve_socket(sockets, idx, ss.get("identifier"),
                              f"{node.name}.{which}", report, ss.get("name"))
        if sock is None:
            report.skipped_props.append(
                f"{node.name}.{which}[{idx}] {ss['name']!r}: index out of range "
                f"(node has {len(sockets)})")
            continue
        if "default_value" not in ss or ss["default_value"] is None:
            continue
        if not hasattr(sock, "default_value"):
            continue
        val = ss["default_value"]
        if is_ref(val):
            val, ok = resolve_ref(val, report)
            if not ok:
                continue
        try:
            sock.default_value = val
        except Exception as exc:
            report.skipped_props.append(
                f"{node.name}.{which}[{idx}] {ss['name']!r} = {val!r}: {exc}")
        for attr in ("hide", "hide_value", "enabled"):
            if ss.get(attr) is not None:
                try:
                    setattr(sock, attr, ss[attr])
                except Exception:
                    pass


def build_nodes(tree, spec, report: BuildReport, build_dep):
    """Create every node, wire zones, apply props, then link."""
    tree.nodes.clear()
    made: dict[str, object] = {}

    # -- 1. create -----------------------------------------------------------
    for ns in spec["nodes"]:
        try:
            node = tree.nodes.new(ns["bl_idname"])
        except Exception as exc:
            report.failed_links.append(
                f"cannot create {ns['bl_idname']} {ns['name']!r}: {exc}")
            continue
        node.name = ns["name"]
        if node.name != ns["name"]:
            report.notes.append(
                f"node renamed {ns['name']!r} -> {node.name!r}")
        made[ns["name"]] = node

    # -- 2. zone pairing (before items, before sockets exist) ---------------
    for ns in spec["nodes"]:
        po = ns.get("paired_output")
        if not po:
            continue
        a, b = made.get(ns["name"]), made.get(po)
        if a is None or b is None:
            continue
        try:
            a.pair_with_output(b)
        except Exception as exc:
            report.notes.append(f"pair {ns['name']}->{po}: {exc}")

    # -- 3. declared item lists (they create the node's variable sockets) ----
    for ns in spec["nodes"]:
        # `zone_items` is the pre-generic spelling; accept both.
        colls = ns.get("item_collections") or ns.get("zone_items")
        if not colls:
            continue
        node = made.get(ns["name"])
        if node is not None:
            _apply_item_collections(node, colls, report)

    # -- 4. referenced node groups (recursive) ------------------------------
    for ns in spec["nodes"]:
        if not ns.get("node_group"):
            continue
        node = made.get(ns["name"])
        if node is None:
            continue
        dep = build_dep(ns["node_group"])
        if dep is None:
            report.missing_refs.append(
                f"node group {ns['node_group']!r} for {ns['name']!r}")
            continue
        # Group nodes take `node_tree`; only modifiers use `node_group`.
        try:
            node.node_tree = dep
        except Exception as exc:
            report.skipped_props.append(f"{ns['name']}.node_tree: {exc}")

    # -- 5. props (must precede socket values: data_type rebuilds sockets) --
    for ns in spec["nodes"]:
        node = made.get(ns["name"])
        if node is None:
            continue
        _set_props(node, ns.get("props", {}), report)
        if ns.get("color_ramp") and getattr(node, "color_ramp", None):
            _apply_color_ramp(node, ns["color_ramp"], report)
        if ns.get("curve_mapping") and getattr(node, "mapping", None) is not None:
            _apply_curve_mapping(node, ns["curve_mapping"], report)

    # -- 6. socket defaults --------------------------------------------------
    for ns in spec["nodes"]:
        node = made.get(ns["name"])
        if node is None:
            continue
        _set_socket_defaults(node, ns.get("inputs", []), list(node.inputs),
                             report, "in")
        _set_socket_defaults(node, ns.get("outputs", []), list(node.outputs),
                             report, "out")

    # -- 7. cosmetics + frame parenting -------------------------------------
    for ns in spec["nodes"]:
        node = made.get(ns["name"])
        if node is None:
            continue
        for attr in ("label", "width", "hide", "mute", "use_custom_color"):
            if ns.get(attr) is not None:
                try:
                    setattr(node, attr, ns[attr])
                except Exception:
                    pass
        if ns.get("color"):
            try:
                node.color = ns["color"]
            except Exception:
                pass
    # Parent after all nodes exist, and set location *after* parenting because
    # Blender stores frame-child locations relative to the frame.
    for ns in spec["nodes"]:
        node = made.get(ns["name"])
        if node is None or not ns.get("parent"):
            continue
        p = made.get(ns["parent"])
        if p is not None:
            try:
                node.parent = p
            except Exception as exc:
                report.notes.append(f"{ns['name']}.parent: {exc}")
    for ns in spec["nodes"]:
        node = made.get(ns["name"])
        if node is None:
            continue
        try:
            node.location = ns["location"]
        except Exception:
            pass

    # -- 8. links ------------------------------------------------------------
    for ls in spec["links"]:
        a, b = made.get(ls["from_node"]), made.get(ls["to_node"])
        if a is None or b is None:
            report.failed_links.append(
                f"{ls['from_node']} -> {ls['to_node']}: node missing")
            continue
        src = resolve_socket(a.outputs, ls["from_index"], ls.get("from_socket"),
                             f"{ls['from_node']}.out", report,
                             ls.get("from_socket_name"))
        dst = resolve_socket(b.inputs, ls["to_index"], ls.get("to_socket"),
                             f"{ls['to_node']}.in", report,
                             ls.get("to_socket_name"))
        if src is None or dst is None:
            report.failed_links.append(
                f"{ls['from_node']}[{ls['from_index']}] -> "
                f"{ls['to_node']}[{ls['to_index']}]: socket not resolvable "
                f"({len(a.outputs)} out / {len(b.inputs)} in)")
            continue
        try:
            link = tree.links.new(src, dst)
            if ls.get("is_muted"):
                link.is_muted = True
        except Exception as exc:
            report.failed_links.append(
                f"{ls['from_node']} -> {ls['to_node']}: {exc}")

    # Group Output "active" flag is easiest to set once links exist.
    for ns in spec["nodes"]:
        node = made.get(ns["name"])
        if node is None:
            continue
        if "is_active_output" in ns.get("props", {}):
            try:
                node.is_active_output = ns["props"]["is_active_output"]
            except Exception:
                pass
    return made


# ---------------------------------------------------------------------------
# public entry points
# ---------------------------------------------------------------------------

def build_tree(spec, name=None, registry=None, report=None, reuse=True):
    """Create (or rebuild) one node tree from `spec`.

    registry: optional {tree_name: spec} used to satisfy Group nodes
              recursively. Without it, Group references resolve only against
              node groups that already exist in the file.
    reuse:    if True and a tree of this name already exists, return it as-is
              instead of rebuilding. Keeps recursive builds cheap and stops
              shared dependencies being rebuilt many times.
    """
    report = report or BuildReport()
    tree_name = name or spec["name"]
    registry = registry or {}

    existing = bpy.data.node_groups.get(tree_name)
    if existing is not None and reuse:
        return existing, report

    tree = existing or bpy.data.node_groups.new(tree_name, spec["bl_idname"])

    def build_dep(dep_name):
        got = bpy.data.node_groups.get(dep_name)
        if got is not None:
            return got
        dep_spec = registry.get(dep_name)
        if dep_spec is None:
            return None
        sub, _ = build_tree(dep_spec, registry=registry, report=report)
        return sub

    build_interface(tree, spec, report)
    build_nodes(tree, spec, report, build_dep)
    return tree, report


def build_material(spec, name=None, registry=None, report=None, reuse=True):
    """Create a material and rebuild its embedded shader tree."""
    report = report or BuildReport()
    mat_name = name or spec["name"]

    existing = bpy.data.materials.get(mat_name)
    if existing is not None and reuse:
        return existing, report

    mat = existing or bpy.data.materials.new(mat_name)
    # Materials need a node tree before we can populate it. use_nodes is
    # deprecated in 5.0 but is still the only switch on older builds.
    if mat.node_tree is None:
        try:
            mat.use_nodes = True
        except Exception:
            pass

    for key, val in (spec.get("props") or {}).items():
        if is_ref(val):
            continue
        try:
            setattr(mat, key, val)
        except Exception:
            pass

    tspec = spec.get("node_tree")
    if tspec and mat.node_tree is not None:
        registry = registry or {}

        def build_dep(dep_name):
            got = bpy.data.node_groups.get(dep_name)
            if got is not None:
                return got
            dep_spec = registry.get(dep_name)
            if dep_spec is None:
                return None
            sub, _ = build_tree(dep_spec, registry=registry, report=report)
            return sub

        build_interface(mat.node_tree, tspec, report)
        build_nodes(mat.node_tree, tspec, report, build_dep)
    return mat, report


def apply_scene(spec, scene=None, report=None):
    """Restore scene-level render state from a scene spec.

    Worth doing before building a compositor tree: a ``Render Layers`` node
    derives its output sockets from the engine and the view layer's enabled
    passes, so a scene left on the default engine produces a node with the
    wrong sockets no matter how faithfully the tree itself is rebuilt.
    """
    import bpy as _bpy
    report = report or BuildReport()
    sc = scene or _bpy.context.scene

    # Engine first: it decides which sub-settings and passes even exist.
    engine = (spec.get("render") or {}).get("engine") or spec.get("engine")
    if engine:
        try:
            sc.render.engine = engine
        except Exception as exc:
            report.skipped_props.append(f"scene.render.engine = {engine!r}: {exc}")

    for key, val in (spec.get("render") or {}).items():
        if key == "engine":
            continue
        try:
            setattr(sc.render, key, val)
        except Exception as exc:
            report.skipped_props.append(f"scene.render.{key}: {exc}")

    for key in ("frame_start", "frame_end"):
        if spec.get(key) is not None:
            try:
                setattr(sc, key, spec[key])
            except Exception:
                pass

    for engine_attr in ("cycles", "eevee"):
        sub = getattr(sc, engine_attr, None)
        if sub is None or not spec.get(engine_attr):
            continue
        for key, val in spec[engine_attr].items():
            if is_ref(val) or key in _UI_ONLY_SCENE_PROPS:
                continue
            try:
                setattr(sub, key, val)
            except Exception:
                pass      # engine-version drift; not worth reporting each one

    for vls in spec.get("view_layers") or []:
        vl = sc.view_layers.get(vls["name"])
        if vl is None and len(sc.view_layers) == 1:
            vl = sc.view_layers[0]     # renamed default layer
        if vl is None:
            report.missing_refs.append(f"view layer {vls['name']!r}")
            continue
        for key, val in (vls.get("props") or {}).items():
            if is_ref(val):
                continue
            try:
                setattr(vl, key, val)
            except Exception:
                pass
        if vls.get("cycles") and getattr(vl, "cycles", None) is not None:
            for key, val in vls["cycles"].items():
                try:
                    setattr(vl.cycles, key, val)
                except Exception:
                    pass

    world = spec.get("world")
    if world:
        w = _bpy.data.worlds.get(world)
        if w is not None:
            sc.world = w
    return sc, report
