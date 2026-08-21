"""
blendkit.rebuild -- turn a blendkit IR back into live Blender datablocks.

This is the faithful half of the toolkit: it makes no assumptions about what the
graph *means*, it just recreates nodes, properties, sockets, links, meshes,
materials, collections and objects exactly as recorded.  Because it is purely
structural it works for any .blend that ``blendkit.ir`` can read.

Rebuild order matters and is handled here:

1.  empty node groups (so group nodes can cross-reference each other)
2.  meshes  -> 3. materials -> 4. objects -> 5. collections
6.  node-group *contents* (needs materials/collections/objects to already exist)
7.  modifiers (needs node groups and objects)

Every operation that can fail on a version mismatch is trapped and recorded in
``RebuildReport.warnings`` rather than raising, so a partial rebuild still gives
you something inspectable plus a list of what did not survive.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

import bpy
import mathutils

# Properties we must never try to write back onto a node.
_NODE_RO = {
    "bl_idname", "bl_label", "bl_description", "bl_icon", "bl_static_type",
    "bl_width_default", "bl_width_min", "bl_width_max", "bl_height_default",
    "bl_height_min", "bl_height_max", "type", "dimensions", "internal_links",
    "is_active_output", "select", "location_absolute",
}

#: enum/bool properties that rebuild the socket list when written, so they have to
#: be applied *before* socket default values.
_STRUCTURAL_PROP_HINTS = (
    "data_type", "domain", "mode", "operation", "input_type", "output_type",
    "component", "rotation_type", "vector_type", "clamp_type", "resolution_mode",
    "count_mode", "scale_mode", "distribute_method", "sample_mode", "mapping",
    "interpolation_type", "feature", "space", "axis", "pivot_axis",
    "use_clamp", "blend_type", "filter_type", "noise_type", "fractal_type",
    "normalize", "invert", "hole_tolerant", "solver", "keep_boundaries",
    "active_item_index", "primitive_type", "curve_type", "handle_type",
)


@dataclass
class RebuildReport:
    """What happened during a rebuild."""
    node_groups: list[str] = field(default_factory=list)
    materials: list[str] = field(default_factory=list)
    meshes: list[str] = field(default_factory=list)
    objects: list[str] = field(default_factory=list)
    collections: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    def warn(self, msg: str) -> None:
        self.warnings.append(msg)

    def summary(self) -> str:
        return (f"rebuilt: {len(self.node_groups)} node groups, "
                f"{len(self.materials)} materials, {len(self.meshes)} meshes, "
                f"{len(self.objects)} objects, {len(self.collections)} collections; "
                f"{len(self.warnings)} warnings")


# --------------------------------------------------------------------------------------
# helpers
# --------------------------------------------------------------------------------------

def _resolve(ref: Any):
    """Resolve an IR ``{"__id__": ..., "name": ...}`` reference against bpy.data."""
    if not isinstance(ref, dict) or "__id__" not in ref:
        return None
    coll = getattr(bpy.data, ref["__id__"], None)
    if coll is None:
        return None
    return coll.get(ref["name"])


def _is_id_ref(value) -> bool:
    return isinstance(value, dict) and "__id__" in value


def _assign(target, attr: str, value, report: RebuildReport, ctx: str) -> bool:
    """Best-effort attribute write with reporting."""
    try:
        current = getattr(target, attr)
    except Exception:
        report.warn(f"{ctx}: no attribute {attr!r}")
        return False
    try:
        if isinstance(current, (mathutils.Vector, mathutils.Color, mathutils.Euler)):
            # length can differ between versions (e.g. 3-float vs 4-float colour)
            n = min(len(current), len(value))
            for i in range(n):
                current[i] = value[i]
        elif isinstance(current, mathutils.Quaternion):
            current[:] = value[:4]
        elif isinstance(current, mathutils.Matrix):
            setattr(target, attr, mathutils.Matrix(value))
        elif hasattr(current, "__len__") and not isinstance(current, str):
            n = min(len(current), len(value))
            for i in range(n):
                current[i] = value[i]
        else:
            setattr(target, attr, value)
        return True
    except Exception as exc:
        report.warn(f"{ctx}: could not set {attr}={value!r} ({exc})")
        return False


def _find_socket(sockets, identifier: str, index: int, name: str | None = None,
                 *, use_identifier: bool = True):
    """Match a socket by identifier, then by name, then by index."""
    if use_identifier:
        for s in sockets:
            if s.identifier == identifier:
                return s
    if name is not None:
        for s in sockets:
            if s.name == name:
                return s
    if 0 <= index < len(sockets):
        return sockets[index]
    return None


#: Nodes whose socket list is generated from a node group's interface.
#:
#: Blender hands out fresh identifiers when an interface is rebuilt --
#: ``Socket_0``, ``Socket_1``, ... -- and ``identifier`` is read-only, so recorded
#: identifiers cannot be restored.  For these nodes socket matching must go
#: straight to *index*, skipping both other strategies:
#:
#: * by name, because an interface may reuse a label (this generator has three
#:   sockets called ``Density``, of two different types);
#: * by identifier, because the recorded identifiers can *alias* -- a file
#:   authored in Blender 4.2 names its sockets ``Input_2``, ``Input_53``, and any
#:   socket added after 4.0 ``Socket_0``, ``Socket_1``.  Those last two are
#:   exactly the strings Blender now generates, so looking up the recorded
#:   ``Socket_1`` finds a live ``Socket_1`` belonging to an entirely different
#:   socket, and the link silently lands in the wrong place.
#:
#: Interface order is preserved by the rebuild, so index is exact.
_IFACE_DERIVED = {"NodeGroupInput", "NodeGroupOutput", "GeometryNodeGroup",
                  "ShaderNodeGroup", "CompositorNodeGroup", "TextureNodeGroup"}


def _iface_derived(node) -> bool:
    return node.bl_idname in _IFACE_DERIVED or hasattr(node, "node_tree")


# --------------------------------------------------------------------------------------
# node trees
# --------------------------------------------------------------------------------------

def _rebuild_interface(tree, items: list[dict], report: RebuildReport) -> None:
    """Recreate a node group's input/output interface (Blender >= 4.0 API)."""
    iface = getattr(tree, "interface", None)
    if iface is None:
        report.warn(f"{tree.name}: no tree.interface (Blender < 4.0 not supported)")
        return
    iface.clear()
    panels: dict[str, Any] = {}
    for item in items:
        if item.get("item_type") == "PANEL":
            try:
                panels[item["name"]] = iface.new_panel(
                    item["name"], description=item.get("description", ""),
                    default_closed=item.get("default_closed", False))
            except Exception as exc:
                report.warn(f"{tree.name}: panel {item['name']!r} failed ({exc})")
            continue
        try:
            sock = iface.new_socket(
                name=item["name"], in_out=item["in_out"],
                socket_type=item["socket_type"],
                parent=panels.get(item.get("parent_panel")),
                description=item.get("description", "") or "")
        except Exception as exc:
            report.warn(f"{tree.name}: interface socket {item['name']!r} failed ({exc})")
            continue
        for attr in ("subtype", "default_attribute_name", "attribute_domain",
                     "hide_value", "hide_in_modifier", "force_non_field",
                     "default_input", "structure_type"):
            if attr in item and item[attr] is not None:
                try:
                    setattr(sock, attr, item[attr])
                except Exception:
                    pass
        for attr in ("min_value", "max_value", "default_value"):
            if attr not in item or item[attr] is None or not hasattr(sock, attr):
                continue
            value = item[attr]
            if _is_id_ref(value):
                # a Material/Object/Collection socket's default is a datablock
                resolved = _resolve(value)
                if resolved is None:
                    report.warn(f"{tree.name}.interface[{item['name']}]: unresolved "
                                f"{attr} -> {value.get('name')!r}")
                    continue
                try:
                    setattr(sock, attr, resolved)
                except Exception as exc:
                    report.warn(f"{tree.name}.interface[{item['name']}]: could not set "
                                f"{attr} pointer ({exc})")
                continue
            _assign(sock, attr, value, report,
                    f"{tree.name}.interface[{item['name']}]")


def _apply_node_properties(node, props: dict, report: RebuildReport, ctx: str) -> None:
    """Apply node RNA properties, structural enums first."""
    def rank(key: str) -> int:
        return 0 if any(h in key for h in _STRUCTURAL_PROP_HINTS) else 1

    for key in sorted(props, key=rank):
        if key in _NODE_RO:
            continue
        value = props[key]
        if _is_id_ref(value):
            resolved = _resolve(value)
            if resolved is None:
                report.warn(f"{ctx}: unresolved {key} -> {value.get('name')!r}")
                continue
            try:
                setattr(node, key, resolved)
            except Exception as exc:
                report.warn(f"{ctx}: could not set pointer {key} ({exc})")
            continue
        try:
            prop = node.bl_rna.properties.get(key)
        except Exception:
            prop = None
        if prop is not None and prop.is_readonly:
            continue
        if prop is not None and prop.type == "ENUM" and isinstance(value, str):
            valid = prop.enum_items.keys()
            if value not in valid:
                report.warn(f"{ctx}: enum {key}={value!r} invalid "
                            f"(valid: {list(valid)[:6]})")
                continue
        _assign(node, key, value, report, ctx)


#: ``data_type`` values, which is what a Capture Attribute item stores, spelled the
#: way the ``new(socket_type, name)`` argument wants them.  Only needed to get the
#: item created; the recorded ``data_type`` is assigned straight afterwards and has
#: the final say, so an entry missing here costs nothing but a warning.
_DATA_TYPE_TO_SOCKET = {
    "FLOAT": "FLOAT", "INT": "INT", "BOOLEAN": "BOOLEAN",
    "FLOAT_VECTOR": "VECTOR", "FLOAT_COLOR": "RGBA", "FLOAT2": "VECTOR",
    "QUATERNION": "ROTATION", "FLOAT4X4": "MATRIX", "BYTE_COLOR": "RGBA",
    "STRING": "STRING", "MENU": "MENU",
}


def _new_item_args(srna, item: dict) -> list:
    """Positional arguments for a dynamic-item collection's ``new()``."""
    args = []
    for param in srna.functions["new"].parameters:
        pid = param.identifier
        if pid == "item":                       # the return value
            continue
        value = item.get(pid)
        if value is None and pid == "socket_type":
            value = _DATA_TYPE_TO_SOCKET.get(item.get("data_type"))
        if value is None and pid == "name":
            value = "Item"
        if value is None and getattr(param, "enum_items", None):
            value = next(iter(param.enum_items)).identifier
        args.append(value)
    return args


def _rebuild_node_items(node, spec: dict, report: RebuildReport, ctx: str) -> None:
    """
    Recreate a node's dynamic socket lists before anything reads its sockets.

    Capture Attribute, Simulation Output, Repeat Output, Bake, Index Switch, Menu
    Switch and For Each Geometry Element all hold their variable sockets in a
    collection rather than in RNA properties (see
    :func:`blendkit.ir._extract_node_items`).  A node created by
    ``nodes.new()`` starts with that collection at its default length -- one item,
    or none -- so the sockets the graph links to do not exist yet.  Getting this
    wrong is quiet: the link either fails or, worse, matches a lower-indexed
    socket and the graph evaluates to something plausible but different.
    """
    for col_name, recorded in (spec.get("items") or {}).items():
        col = getattr(node, col_name, None)
        srna = getattr(col, "bl_rna", None)
        if srna is None or "new" not in srna.functions:
            report.warn(f"{ctx}: no rebuildable {col_name} on this Blender version "
                        f"({len(recorded)} item(s) recorded)")
            continue
        try:
            col.clear()
        except Exception as exc:
            report.warn(f"{ctx}.{col_name}: could not clear ({exc})")
        for i, item in enumerate(recorded):
            try:
                new = col.new(*_new_item_args(srna, item))
            except Exception as exc:
                report.warn(f"{ctx}.{col_name}[{i}]: could not create "
                            f"{item.get('name')!r} ({exc})")
                continue
            for key, value in item.items():
                if getattr(new, key, None) != value:
                    _assign(new, key, value, report, f"{ctx}.{col_name}[{i}]")


def _apply_node_data(node, data: dict, report: RebuildReport, ctx: str) -> None:
    if "color_ramp" in data and getattr(node, "color_ramp", None) is not None:
        cr = node.color_ramp
        spec = data["color_ramp"]
        try:
            cr.color_mode = spec["color_mode"]
            cr.interpolation = spec["interpolation"]
            cr.hue_interpolation = spec["hue_interpolation"]
        except Exception:
            pass
        elems = spec["elements"]
        while len(cr.elements) > max(1, len(elems)):
            cr.elements.remove(cr.elements[-1])
        for i, espec in enumerate(elems):
            if i < len(cr.elements):
                el = cr.elements[i]
            else:
                el = cr.elements.new(espec["position"])
            el.position = espec["position"]
            col = list(espec["color"])
            if len(col) == 3:
                col.append(espec.get("alpha", 1.0))
            _assign(el, "color", col, report, f"{ctx}.color_ramp[{i}]")

    if "curve_mapping" in data and isinstance(getattr(node, "mapping", None),
                                              bpy.types.CurveMapping):
        cm = node.mapping
        spec = data["curve_mapping"]
        for attr in ("extend", "use_clip", "clip_min_x", "clip_min_y",
                     "clip_max_x", "clip_max_y", "tone"):
            if spec.get(attr) is not None:
                try:
                    setattr(cm, attr, spec[attr])
                except Exception:
                    pass
        for ci, pts in enumerate(spec["curves"]):
            if ci >= len(cm.curves):
                break
            curve = cm.curves[ci]
            while len(curve.points) > len(pts) and len(curve.points) > 2:
                curve.points.remove(curve.points[-1])
            for pi, p in enumerate(pts):
                x, y = p["location"][0], p["location"][1]
                if pi < len(curve.points):
                    curve.points[pi].location = (x, y)
                else:
                    curve.points.new(x, y)
                try:
                    curve.points[pi].handle_type = p["handle_type"]
                except Exception:
                    pass
        try:
            cm.update()
        except Exception:
            pass


def _apply_socket_defaults(node, specs: list[dict], is_input: bool,
                           report: RebuildReport, ctx: str) -> None:
    if node.bl_idname == "NodeReroute":
        # A reroute carries no value -- its socket type is inferred from whatever
        # gets linked to it, so a recorded default is both meaningless and likely
        # to be the wrong shape by the time we get here.
        return
    sockets = node.inputs if is_input else node.outputs
    iface = _iface_derived(node)
    for spec in specs:
        if spec["default_value"] is None:
            continue
        sock = _find_socket(sockets, spec["identifier"], spec["index"],
                            None if iface else spec["name"],
                            use_identifier=not iface)
        if sock is None or not hasattr(sock, "default_value"):
            continue
        value = spec["default_value"]
        if _is_id_ref(value):
            resolved = _resolve(value)
            if resolved is None:
                report.warn(f"{ctx}: unresolved socket ID {value.get('name')!r}")
                continue
            try:
                sock.default_value = resolved
            except Exception as exc:
                report.warn(f"{ctx}: socket ID assign failed ({exc})")
            continue
        _assign(sock, "default_value", value, report,
                f"{ctx}.{'in' if is_input else 'out'}[{spec['name']}]")


def populate_node_tree(tree, spec: dict, report: RebuildReport) -> None:
    """Fill an existing (empty) node tree from its IR spec."""
    ctx0 = f"tree[{spec['name']}]"
    tree.nodes.clear()
    _rebuild_interface(tree, spec.get("interface") or [], report)

    created: dict[str, Any] = {}
    # frames first so children can be parented
    ordered = sorted(spec["nodes"], key=lambda n: n["bl_idname"] != "NodeFrame")

    for nspec in ordered:
        try:
            node = tree.nodes.new(nspec["bl_idname"])
        except Exception as exc:
            report.warn(f"{ctx0}: cannot create {nspec['bl_idname']} "
                        f"({nspec['name']}): {exc}")
            continue
        node.name = nspec["name"]
        node.label = nspec["label"]
        created[nspec["name"]] = node

        _apply_node_properties(node, nspec.get("properties", {}), report,
                               f"{ctx0}.{nspec['name']}[{nspec['bl_idname']}]")
        # before socket defaults: these create the node's variable sockets
        _rebuild_node_items(node, nspec, report, f"{ctx0}.{nspec['name']}")
        _apply_node_data(node, nspec.get("data", {}), report,
                         f"{ctx0}.{nspec['name']}")
        _apply_socket_defaults(node, nspec["inputs"], True, report,
                               f"{ctx0}.{nspec['name']}")
        _apply_socket_defaults(node, nspec["outputs"], False, report,
                               f"{ctx0}.{nspec['name']}")

        node.location = nspec["location"]
        node.width = nspec["width"]
        if nspec.get("height"):
            try:
                node.height = nspec["height"]
            except Exception:
                pass
        node.mute = nspec["mute"]
        node.hide = nspec["hide"]
        node.use_custom_color = nspec["use_custom_color"]
        _assign(node, "color", nspec["color"], report, f"{ctx0}.{nspec['name']}")

    # parenting (frames)
    for nspec in spec["nodes"]:
        parent = nspec.get("parent")
        if parent and nspec["name"] in created and parent in created:
            try:
                created[nspec["name"]].parent = created[parent]
                created[nspec["name"]].location = nspec["location"]
            except Exception as exc:
                report.warn(f"{ctx0}: parenting {nspec['name']} failed ({exc})")

    # Zone pairing.  A Simulation/Repeat/For Each *input* node has no items of its
    # own -- it mirrors the matching output node's, and only once paired does it
    # grow the sockets the links need.  Both nodes must exist first, so this cannot
    # happen in the creation loop above.
    for nspec in spec["nodes"]:
        paired = (nspec.get("data") or {}).get("paired_output")
        node = created.get(nspec["name"])
        if not paired or node is None or not hasattr(node, "pair_with_output"):
            continue
        out_node = created.get(paired)
        if out_node is None:
            report.warn(f"{ctx0}: {nspec['name']} has no output node {paired!r} "
                        f"to pair with")
            continue
        try:
            node.pair_with_output(out_node)
        except Exception as exc:
            report.warn(f"{ctx0}: pairing {nspec['name']} with {paired} failed ({exc})")

    # Links.  Multi-input sockets hand out multi_input_sort_id in creation order and
    # evaluate descending, so creating links in ascending recorded sort_id reproduces
    # the original order.  A stable sort leaves single-input links where they were.
    ordered_links = sorted(spec["links"],
                           key=lambda l: l.get("multi_input_sort_id") or 0)
    for lspec in ordered_links:
        a = created.get(lspec["from_node"])
        b = created.get(lspec["to_node"])
        if a is None or b is None:
            report.warn(f"{ctx0}: link endpoint missing "
                        f"{lspec['from_node']} -> {lspec['to_node']}")
            continue
        so = _find_socket(a.outputs, lspec["from_socket"], lspec["from_index"],
                          use_identifier=not _iface_derived(a))
        si = _find_socket(b.inputs, lspec["to_socket"], lspec["to_index"],
                          use_identifier=not _iface_derived(b))
        if so is None or si is None:
            report.warn(f"{ctx0}: socket missing for link "
                        f"{lspec['from_node']}.{lspec['from_socket']} -> "
                        f"{lspec['to_node']}.{lspec['to_socket']}")
            continue
        try:
            link = tree.links.new(so, si)
            if lspec.get("is_muted"):
                link.is_muted = True
        except Exception as exc:
            report.warn(f"{ctx0}: link failed ({exc})")


# --------------------------------------------------------------------------------------
# meshes
# --------------------------------------------------------------------------------------

def rebuild_mesh(spec: dict, report: RebuildReport, name: str | None = None):
    """Recreate a mesh datablock from captured vertex/loop/polygon arrays."""
    name = name or spec["name"]
    me = bpy.data.meshes.new(name)

    verts = spec.get("vertices") or []
    coords = [tuple(verts[i:i + 3]) for i in range(0, len(verts), 3)]

    loops = spec.get("loops") or []
    totals = spec.get("loop_totals") or []
    faces, cursor = [], 0
    for t in totals:
        faces.append(tuple(loops[cursor:cursor + t]))
        cursor += t

    edges_flat = spec.get("edges") or []
    loose_edges = []
    if not faces and edges_flat:
        loose_edges = [tuple(edges_flat[i:i + 2]) for i in range(0, len(edges_flat), 2)]

    me.from_pydata(coords, loose_edges, faces)
    me.update()

    for mref in spec.get("materials", []):
        mat = _resolve(mref) if mref else None
        me.materials.append(mat)

    pm = spec.get("polygon_materials") or []
    for i, poly in enumerate(me.polygons):
        if i < len(pm):
            try:
                poly.material_index = pm[i]
            except Exception:
                pass
    ss = spec.get("shade_smooth") or []
    for i, poly in enumerate(me.polygons):
        if i < len(ss):
            poly.use_smooth = bool(ss[i])

    for uv_name, flat in (spec.get("uv_layers") or {}).items():
        layer = me.uv_layers.get(uv_name) or me.uv_layers.new(name=uv_name)
        data = layer.uv if hasattr(layer, "uv") else layer.data
        n = min(len(data), len(flat) // 2)
        for i in range(n):
            target = data[i]
            pair = (flat[2 * i], flat[2 * i + 1])
            if hasattr(target, "vector"):
                target.vector = pair
            else:
                target.uv = pair

    for attr_name, aspec in (spec.get("attributes") or {}).items():
        if attr_name in me.attributes:
            # Already there: a UV map is a FLOAT2 corner attribute too, so an IR that
            # recorded it as both would otherwise get a second layer named UVMap.001.
            continue
        try:
            attr = me.attributes.new(attr_name, aspec["data_type"], aspec["domain"])
        except Exception as exc:
            report.warn(f"mesh[{name}]: attribute {attr_name!r} failed ({exc})")
            continue
        values = aspec.get("values") or []
        for i, item in enumerate(attr.data):
            if i >= len(values):
                break
            for cand in ("value", "vector", "color"):
                if hasattr(item, cand):
                    _assign(item, cand, values[i], report, f"mesh[{name}].{attr_name}")
                    break

    me.update()
    report.meshes.append(name)
    return me


# --------------------------------------------------------------------------------------
# materials
# --------------------------------------------------------------------------------------

def rebuild_material(spec: dict, report: RebuildReport):
    name = spec["name"]
    mat = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    for attr in ("blend_method", "use_backface_culling", "metallic", "roughness"):
        if spec.get(attr) is not None:
            try:
                setattr(mat, attr, spec[attr])
            except Exception:
                pass
    if spec.get("diffuse_color"):
        _assign(mat, "diffuse_color", spec["diffuse_color"], report, f"material[{name}]")

    if spec.get("node_tree"):
        # use_nodes is deprecated from Blender 6.0; node_tree already exists there.
        if mat.node_tree is None and hasattr(mat, "use_nodes"):
            try:
                mat.use_nodes = True
            except Exception:
                pass
        if mat.node_tree is None:
            report.warn(f"material[{name}]: no node_tree available")
        else:
            populate_node_tree(mat.node_tree, spec["node_tree"], report)
    report.materials.append(name)
    return mat


# --------------------------------------------------------------------------------------
# objects / collections / modifiers
# --------------------------------------------------------------------------------------

def rebuild_object(spec: dict, report: RebuildReport, link_to=None):
    name = spec["name"]
    data = None
    if spec["type"] == "MESH":
        if "mesh" in spec:
            data = rebuild_mesh(spec["mesh"], report, name=spec["mesh"]["name"])
        else:
            data = bpy.data.meshes.new(name)
    obj = bpy.data.objects.new(name, data)

    obj.rotation_mode = spec.get("rotation_mode", "XYZ")
    if spec.get("matrix_world"):
        try:
            obj.matrix_world = mathutils.Matrix(spec["matrix_world"])
        except Exception:
            _assign(obj, "location", spec["location"], report, f"object[{name}]")
    else:
        _assign(obj, "location", spec["location"], report, f"object[{name}]")
        _assign(obj, "rotation_euler", spec["rotation_euler"], report, f"object[{name}]")
        _assign(obj, "scale", spec["scale"], report, f"object[{name}]")

    obj.hide_viewport = spec.get("hide_viewport", False)
    obj.hide_render = spec.get("hide_render", False)

    # material slots beyond what the mesh already provides
    for i, mref in enumerate(spec.get("material_slots") or []):
        mat = _resolve(mref) if mref else None
        while len(obj.material_slots) <= i:
            obj.data.materials.append(None)
        try:
            obj.material_slots[i].material = mat
        except Exception as exc:
            report.warn(f"object[{name}]: slot {i} failed ({exc})")

    target = link_to if link_to is not None else bpy.context.scene.collection
    target.objects.link(obj)
    report.objects.append(name)
    return obj


def apply_modifiers(obj, spec: dict, report: RebuildReport) -> None:
    for mspec in spec.get("modifiers", []):
        try:
            mod = obj.modifiers.new(mspec["name"], mspec["type"])
        except Exception as exc:
            report.warn(f"object[{obj.name}]: modifier {mspec['type']} failed ({exc})")
            continue
        for key, value in (mspec.get("properties") or {}).items():
            if _is_id_ref(value):
                resolved = _resolve(value)
                if resolved is None:
                    report.warn(f"object[{obj.name}].{mspec['name']}: "
                                f"unresolved {key} -> {value.get('name')!r}")
                    continue
                try:
                    setattr(mod, key, resolved)
                except Exception as exc:
                    report.warn(f"object[{obj.name}].{mspec['name']}: "
                                f"{key} pointer failed ({exc})")
                continue
            prop = mod.bl_rna.properties.get(key)
            if prop is None or prop.is_readonly:
                continue
            _assign(mod, key, value, report, f"object[{obj.name}].{mspec['name']}")
        for key, value in (mspec.get("node_group_overrides") or {}).items():
            try:
                mod[key] = _resolve(value) if _is_id_ref(value) else value
            except Exception as exc:
                report.warn(f"object[{obj.name}]: override {key} failed ({exc})")


def rebuild_collections(ir: dict, report: RebuildReport) -> None:
    for name, spec in (ir.get("collections") or {}).items():
        if name == "Collection":
            continue
        coll = bpy.data.collections.get(name) or bpy.data.collections.new(name)
        _assign(coll, "instance_offset", spec.get("instance_offset", [0, 0, 0]),
                report, f"collection[{name}]")
        for obj_name in spec.get("objects", []):
            obj = bpy.data.objects.get(obj_name)
            if obj is None:
                continue
            if obj.name not in coll.objects:
                try:
                    coll.objects.link(obj)
                except Exception as exc:
                    report.warn(f"collection[{name}]: link {obj_name} failed ({exc})")
        report.collections.append(name)
    # parent/child links
    for name, spec in (ir.get("collections") or {}).items():
        coll = bpy.data.collections.get(name)
        if coll is None:
            continue
        for child in spec.get("children", []):
            c = bpy.data.collections.get(child)
            if c is not None and c.name not in coll.children:
                try:
                    coll.children.link(c)
                except Exception:
                    pass


# --------------------------------------------------------------------------------------
# images
# --------------------------------------------------------------------------------------

def rebuild_images(ir: dict, report: RebuildReport, *,
                   search_dirs: list[str] | None = None,
                   placeholder: bool = True) -> dict[str, str]:
    """
    Make the image datablocks a material graph refers to exist.

    Pixel data is *not* in the IR (it would be hundreds of MB of packed photos), so
    for each record we try, in order:

    1. load the original ``filepath`` if it still resolves,
    2. load ``<dir>/<name>`` from any of *search_dirs*,
    3. create a flat placeholder of the recorded size (so the graph is complete and
       the file renders, just untextured).

    Returns a map of image name -> how it was satisfied.
    """
    import os

    status: dict[str, str] = {}
    for name, spec in (ir.get("images") or {}).items():
        if name in bpy.data.images:
            status[name] = "existing"
            continue

        candidates = []
        fp = spec.get("filepath")
        if fp:
            candidates.append(bpy.path.abspath(fp))
        for d in (search_dirs or []):
            candidates.append(os.path.join(d, name))
            if fp:
                candidates.append(os.path.join(d, os.path.basename(fp)))

        img = None
        for cand in candidates:
            if cand and os.path.isfile(cand):
                try:
                    img = bpy.data.images.load(cand, check_existing=True)
                    img.name = name
                    status[name] = f"loaded:{cand}"
                    break
                except Exception:
                    continue

        if img is None:
            if not placeholder:
                status[name] = "missing"
                continue
            size = spec.get("size") or [1024, 1024]
            w = int(size[0]) or 1024
            h = int(size[1]) or 1024
            img = bpy.data.images.new(name, width=w, height=h,
                                      alpha=bool(spec.get("alpha_mode") != "NONE"))
            img.generated_color = (0.5, 0.5, 0.5, 1.0)
            status[name] = "placeholder"
            report.warn(f"image {name!r}: pixel data unavailable, "
                        f"created {w}x{h} placeholder")

        cs = spec.get("colorspace")
        if cs:
            try:
                img.colorspace_settings.name = cs
            except Exception:
                pass
        if spec.get("source"):
            try:
                img.source = spec["source"]
            except Exception:
                pass
    return status


# --------------------------------------------------------------------------------------
# top level
# --------------------------------------------------------------------------------------

def rebuild_all(ir: dict, *, link_scene: bool = True,
                link_source_collections: bool = False,
                images: bool = True,
                image_search_dirs: list[str] | None = None) -> RebuildReport:
    """
    Rebuild everything in *ir* into the current .blend.

    Objects that belong to a collection in the IR are linked only into that
    collection; everything else goes to the scene root (when *link_scene*).  That
    keeps instance sources (facade panels reached via Collection Info) out of the
    render, exactly as in the source file.  Set *link_source_collections* to also
    make those collections children of the scene collection for inspection.
    """
    report = RebuildReport()
    scene_root = bpy.context.scene.collection

    # which objects are owned by a non-root IR collection?
    owned: dict[str, str] = {}
    for cname, cspec in (ir.get("collections") or {}).items():
        if cname == "Collection":
            continue
        for obj_name in cspec.get("objects", []):
            owned.setdefault(obj_name, cname)

    # 1. empty node groups first, so group nodes can point at each other
    for name, spec in (ir.get("node_groups") or {}).items():
        if name in bpy.data.node_groups:
            continue
        try:
            bpy.data.node_groups.new(name, spec["bl_idname"])
        except Exception as exc:
            report.warn(f"node group {name!r} could not be created ({exc})")

    # 2. materials (may reference images)
    if images:
        rebuild_images(ir, report, search_dirs=image_search_dirs)
    for name, spec in (ir.get("materials") or {}).items():
        rebuild_material(spec, report)

    # 3. collection shells, before objects, so objects can be linked straight in
    for cname in (ir.get("collections") or {}):
        if cname == "Collection":
            continue
        if cname not in bpy.data.collections:
            bpy.data.collections.new(cname)

    # 4. objects (+ their meshes)
    for name, spec in (ir.get("objects") or {}).items():
        if name in bpy.data.objects:
            continue
        target = None
        if name in owned:
            target = bpy.data.collections.get(owned[name])
        elif link_scene:
            target = scene_root
        if target is None:
            target = scene_root if link_scene else None
        if target is None:
            continue
        rebuild_object(spec, report, link_to=target)

    # 5. collection properties + hierarchy
    rebuild_collections(ir, report)
    if link_source_collections:
        for cname in (ir.get("collections") or {}):
            coll = bpy.data.collections.get(cname)
            if coll and cname != "Collection" and cname not in scene_root.children:
                try:
                    scene_root.children.link(coll)
                except Exception:
                    pass

    # 6. node group contents (needs materials/collections/objects)
    for name, spec in (ir.get("node_groups") or {}).items():
        tree = bpy.data.node_groups.get(name)
        if tree is None:
            continue
        populate_node_tree(tree, spec, report)
        report.node_groups.append(name)

    # 7. modifiers last
    for name, spec in (ir.get("objects") or {}).items():
        obj = bpy.data.objects.get(name)
        if obj is None or not spec.get("modifiers") or obj.modifiers:
            continue
        apply_modifiers(obj, spec, report)

    return report
