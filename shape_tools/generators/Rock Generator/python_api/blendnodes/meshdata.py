"""Lift authored mesh data out of a .blend and rebuild it without one.

Node trees are logic and can be regenerated from a spec. A *sculpted* mesh and
a *hand-painted* vertex group are neither: they are irreducible data. If the
workflow's input geometry was authored by hand, the only way to reproduce the
result without the original file is to carry that data along.

Arrays are stored as zlib-compressed, base64-encoded ``struct`` blobs so the
generated modules stay compact (a 1837-vertex terrain costs ~30 KB rather than
~150 KB of Python float literals) and import with no third-party dependency.

``dump_mesh`` needs bpy and runs at extract time; ``build_mesh`` needs bpy and
runs at reconstruct time; ``encode``/``decode`` need neither.
"""

import base64
import struct
import zlib

_FMT = {"f": "f", "i": "i", "b": "?"}


def encode(values, kind="f"):
    """Pack a flat sequence of numbers into a compact base64 blob."""
    seq = list(values)
    raw = struct.pack(f"<{len(seq)}{_FMT[kind]}", *seq)
    return base64.b64encode(zlib.compress(raw, 9)).decode("ascii")


def decode(blob, kind="f"):
    """Unpack what `encode` produced back into a flat tuple."""
    raw = zlib.decompress(base64.b64decode(blob))
    n = len(raw) // struct.calcsize(_FMT[kind])
    return struct.unpack(f"<{n}{_FMT[kind]}", raw)


def chunk(flat, size):
    it = iter(flat)
    return [tuple(next(it) for _ in range(size)) for _ in range(len(flat) // size)]


# ---------------------------------------------------------------------------
# extract
# ---------------------------------------------------------------------------

# Attributes Blender derives or owns; re-creating them by hand either fails or
# fights the generated mesh.
_SKIP_ATTRS = ("position", ".", "sharp_face", "material_index")

_ATTR_KIND = {
    "FLOAT": ("f", 1), "INT": ("i", 1), "INT8": ("i", 1),
    "BOOLEAN": ("b", 1), "FLOAT2": ("f", 2), "FLOAT_VECTOR": ("f", 3),
    "FLOAT_COLOR": ("f", 4), "BYTE_COLOR": ("f", 4), "QUATERNION": ("f", 4),
}


def dump_mesh(ob):
    """Serialise one mesh object: geometry, UVs, vertex groups, attributes."""
    me = ob.data

    verts = [0.0] * (len(me.vertices) * 3)
    me.vertices.foreach_get("co", verts)

    loop_verts = [0] * len(me.loops)
    me.loops.foreach_get("vertex_index", loop_verts)
    poly_starts = [0] * len(me.polygons)
    poly_totals = [0] * len(me.polygons)
    me.polygons.foreach_get("loop_start", poly_starts)
    me.polygons.foreach_get("loop_total", poly_totals)

    # Edges must be carried explicitly, not left to be derived from the faces.
    # Deriving them gives the right edge *set* in the right *order* but with each
    # pair wound the other way, and Catmull-Clark subdivision is sensitive to
    # that: on the 8-vertex rock hull, letting Blender rebuild the edges moved
    # 434 of the 24578 output vertices (max delta 1.35). Loose edges — which no
    # face mentions — would be lost entirely.
    edges = [0] * (len(me.edges) * 2)
    me.edges.foreach_get("vertices", edges)

    d = {
        "name": ob.name,
        "mesh_name": me.name,
        "object": {
            "location": list(ob.location),
            "rotation_euler": list(ob.rotation_euler),
            "rotation_mode": ob.rotation_mode,
            "scale": list(ob.scale),
        },
        "counts": {"vertices": len(me.vertices), "edges": len(me.edges),
                   "loops": len(me.loops), "polygons": len(me.polygons)},
        "vertices": encode(verts, "f"),
        "edges": encode(edges, "i"),
        "loop_verts": encode(loop_verts, "i"),
        "poly_starts": encode(poly_starts, "i"),
        "poly_totals": encode(poly_totals, "i"),
        "materials": [ms.material.name if ms.material else None
                      for ms in ob.material_slots],
        "uv_layers": {},
        "vertex_groups": {},
        "attributes": [],
    }

    for uv in me.uv_layers:
        flat = [0.0] * (len(me.loops) * 2)
        uv.uv.foreach_get("vector", flat)
        d["uv_layers"][uv.name] = encode(flat, "f")

    # Vertex groups are the reason this module exists: the Named Attribute node
    # can read them, but they never appear in mesh.attributes, so an attribute
    # sweep misses them entirely.
    for vg in ob.vertex_groups:
        idx, wts = [], []
        for v in me.vertices:
            for g in v.groups:
                if g.group == vg.index:
                    idx.append(v.index)
                    wts.append(g.weight)
                    break
        d["vertex_groups"][vg.name] = {
            "index": vg.index,
            "indices": encode(idx, "i"),
            "weights": encode(wts, "f"),
            "count": len(idx),
        }

    if me.polygons:
        smooth = [False] * len(me.polygons)
        me.polygons.foreach_get("use_smooth", smooth)
        if any(smooth):
            d["poly_smooth"] = encode(smooth, "b")

    mat_idx = [0] * len(me.polygons)
    me.polygons.foreach_get("material_index", mat_idx)
    if any(mat_idx):
        d["material_index"] = encode(mat_idx, "i")

    for a in me.attributes:
        if a.name.startswith(".") or a.name in _SKIP_ATTRS:
            continue
        if a.name in d["uv_layers"]:
            continue
        kindsize = _ATTR_KIND.get(a.data_type)
        if kindsize is None:
            continue
        kind, ncomp = kindsize
        field = {1: "value", 2: "vector", 3: "vector", 4: "color"}[ncomp]
        if a.data_type in ("FLOAT_COLOR", "BYTE_COLOR"):
            field = "color"
        elif a.data_type == "QUATERNION":
            field = "value"
        flat = [0] * (len(a.data) * ncomp)
        try:
            a.data.foreach_get(field, flat)
        except Exception:
            continue
        d["attributes"].append({
            "name": a.name, "domain": a.domain, "data_type": a.data_type,
            "data": encode(flat, kind),
        })

    return d


# ---------------------------------------------------------------------------
# rebuild
# ---------------------------------------------------------------------------

def build_mesh(spec, name=None, collection=None):
    """Recreate the object described by `spec` in the current file."""
    import bpy

    ob_name = name or spec["name"]
    me = bpy.data.meshes.new(spec.get("mesh_name") or ob_name)

    verts = chunk(decode(spec["vertices"], "f"), 3)
    loop_verts = decode(spec["loop_verts"], "i")
    starts = decode(spec["poly_starts"], "i")
    totals = decode(spec["poly_totals"], "i")
    faces = [tuple(loop_verts[s:s + t]) for s, t in zip(starts, totals)]
    edges = chunk(decode(spec["edges"], "i"), 2) if spec.get("edges") else []

    # from_pydata preserves vertex order and per-face loop order, which is what
    # keeps a position checksum comparable against the original. Handing it the
    # stored edges keeps their order *and* winding too; it writes them verbatim
    # and its calc_edges pass only appends face edges that are still missing, so
    # a complete edge list means nothing is regenerated and nothing duplicated.
    me.from_pydata(verts, edges, faces)
    me.update()

    ob = bpy.data.objects.new(ob_name, me)
    for key, val in (spec.get("object") or {}).items():
        try:
            setattr(ob, key, val)
        except Exception:
            pass

    for uv_name, blob in (spec.get("uv_layers") or {}).items():
        layer = me.uv_layers.get(uv_name) or me.uv_layers.new(name=uv_name)
        flat = list(decode(blob, "f"))
        if len(flat) == len(me.loops) * 2:
            layer.uv.foreach_set("vector", flat)

    if spec.get("poly_smooth"):
        smooth = list(decode(spec["poly_smooth"], "b"))
        if len(smooth) == len(me.polygons):
            me.polygons.foreach_set("use_smooth", smooth)

    # from_pydata creates faces flat, which materialises a `sharp_face`
    # attribute. Setting use_smooth above zeroes it but does not remove it, and
    # an all-False sharp_face is not inert: geometry nodes propagate it to the
    # output, so the evaluated mesh carries an attribute the original never had.
    sharp = me.attributes.get("sharp_face")
    if sharp is not None and not any(d.value for d in sharp.data):
        me.attributes.remove(sharp)

    if spec.get("material_index"):
        mi = list(decode(spec["material_index"], "i"))
        if len(mi) == len(me.polygons):
            me.polygons.foreach_set("material_index", mi)

    for mat_name in spec.get("materials") or []:
        ob.data.materials.append(bpy.data.materials.get(mat_name)
                                 if mat_name else None)

    for vg_name, vg in (spec.get("vertex_groups") or {}).items():
        group = ob.vertex_groups.get(vg_name) or ob.vertex_groups.new(name=vg_name)
        idx = decode(vg["indices"], "i")
        wts = decode(vg["weights"], "f")
        # add() takes a list per call; one call per distinct weight would be
        # 1800 calls, so group indices by weight instead.
        by_weight = {}
        for i, w in zip(idx, wts):
            by_weight.setdefault(round(w, 6), []).append(i)
        for w, indices in by_weight.items():
            group.add(indices, w, "REPLACE")

    for aspec in spec.get("attributes") or []:
        kind, ncomp = _ATTR_KIND[aspec["data_type"]]
        attr = me.attributes.get(aspec["name"])
        if attr is None:
            attr = me.attributes.new(aspec["name"], aspec["data_type"],
                                     aspec["domain"])
        field = {1: "value", 2: "vector", 3: "vector", 4: "color"}[ncomp]
        flat = list(decode(aspec["data"], kind))
        if len(flat) == len(attr.data) * ncomp:
            attr.data.foreach_set(field, flat)

    me.update()
    coll = collection or bpy.context.scene.collection
    coll.objects.link(ob)
    return ob
