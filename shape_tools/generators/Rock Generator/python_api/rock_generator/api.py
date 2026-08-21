"""Public API for the rock generator, rebuilt in Python from the source .blend.

Nothing here opens or needs ``Rock_GN.blend``. The node trees come from
generated specs (``rock_generator.trees``), the sculpted terrain and its painted
weights come from generated mesh data (``rock_generator.meshes``), and the
runtime that turns specs into live datablocks is project-agnostic
(``blendnodes.runtime``).

Typical use::

    import bpy
    from rock_generator import api, RockParams, ScatterParams

    bpy.ops.wm.read_homefile(use_empty=True)
    api.ensure_library()

    rock = api.create_rock(RockParams(seed=6, slice_strength=2.0))
    ground = api.scatter_rocks(ScatterParams(variants=8))

    print(api.evaluate(rock))
"""

import bpy

from blendnodes.meshdata import build_mesh
from blendnodes.modifiers import (add_nodes_modifier, set_node_input,
                                  input_identifiers)
from blendnodes.runtime import BuildReport, apply_scene, build_material, build_tree

from .meshes import MESHES
from .params import RockParams, ScatterParams
from .trees import MATERIALS, SCENES, TREES

ROCK_TREE = "Rock_GN"
SCATTER_TREE = "Distribute Rocks"
TERRAIN_OBJECT = "Plane"
ROCK_INPUT_OBJECT = "Rock_GN"

# The source file's input hull: a 2m cube resting on z=0, not centred. Vertex
# order, face winding and edge winding are all reproduced exactly, because
# Subdivision Surface derives its output from them — a differently-wound cube
# gives a visually similar rock with different vertices. Edge winding alone
# accounts for 434 of 24578 output vertices moving, so it is not cosmetic.
_CUBE_VERT_SIGNS = [(x, y, z) for x in (-1, 1) for y in (-1, 1) for z in (0, 1)]
_CUBE_EDGES = [(2, 0), (0, 1), (1, 3), (3, 2), (6, 2), (3, 7),
               (7, 6), (4, 6), (7, 5), (5, 4), (0, 4), (5, 1)]
_CUBE_FACES = [(0, 1, 3, 2), (2, 3, 7, 6), (6, 7, 5, 4),
               (4, 5, 1, 0), (2, 6, 4, 0), (7, 3, 1, 5)]


# ---------------------------------------------------------------------------
# library
# ---------------------------------------------------------------------------

def ensure_library(scene=True, report=None):
    """Build every material and node group this API needs. Idempotent.

    Materials are built before trees because ``Rock_GN`` has a Material socket
    whose default is a datablock reference; if the material does not exist yet
    the reference resolves to None and the rock comes out unshaded.
    """
    report = report or BuildReport()

    for name, spec in MATERIALS.items():
        build_material(spec, registry=TREES, report=report)
    for name, spec in TREES.items():
        build_tree(spec, registry=TREES, report=report)
    if scene:
        for sspec in SCENES:
            apply_scene(sspec, report=report)
    return report


def _tree(name):
    tree = bpy.data.node_groups.get(name)
    if tree is None:
        raise RuntimeError(
            f"node group {name!r} not built - call ensure_library() first")
    return tree


# ---------------------------------------------------------------------------
# rocks
# ---------------------------------------------------------------------------

def create_rock(params=None, name="Rock", collection=None, size=2.0,
                location=None, scale=None, exact_input=True):
    """Create one procedural rock: a cube driven by the ``Rock_GN`` tree.

    The input is a plain 8-vertex cube. The tree subdivides it to level 5 and
    reshapes it, so the cube is only a starting hull — but its *size* still
    matters, because the cut stage scales its sphere spacing and radius by
    0.3 x the bounding-box diagonal. Doubling the cube does not double the
    detail; it rescales the whole result.

    exact_input
        Use the input mesh lifted from the source file (identical vertices,
        edges, winding and UVs) so the result is checksum-identical to the
        .blend. Set False, or pass a non-default `size`, to generate the cube.
    location, scale
        Left at None, the source object's own transform is kept. Geometry Nodes
        works in object-local space, so overriding these moves the rock without
        changing its shape.

    Returns the new object. Its geometry stays procedural: read it back with
    `evaluate`, or bake it with `realize`.
    """
    params = params or RockParams()

    if exact_input and size == 2.0 and MESHES.get(ROCK_INPUT_OBJECT):
        ob = build_mesh(MESHES[ROCK_INPUT_OBJECT], name=name,
                        collection=collection)
        ob.modifiers.clear()
    else:
        me = bpy.data.meshes.new(f"{name}_input")
        h = size / 2.0
        verts = [(x * h, y * h, z * size) for x, y, z in _CUBE_VERT_SIGNS]
        me.from_pydata(verts, _CUBE_EDGES, _CUBE_FACES)
        me.update()
        ob = bpy.data.objects.new(name, me)
        (collection or bpy.context.scene.collection).objects.link(ob)

    if location is not None:
        ob.location = location
    if scale is not None:
        ob.scale = scale

    tree = _tree(ROCK_TREE)
    values = params.to_socket_values(materials=bpy.data.materials)
    md, unknown = add_nodes_modifier(ob, tree, values, name=ROCK_TREE)
    if unknown:
        raise RuntimeError(f"{ROCK_TREE} has no input socket(s): {unknown}")
    return ob


def rock_variants(count, base=None, collection=None, spacing=3.0, size=1.0):
    """Create `count` rocks that differ only by seed, laid out in a row.

    This is the cheap way to see what the seed actually does, and it mirrors
    what ``Distribute Rocks`` does internally to fill its instance library.
    """
    base = base or RockParams()
    out = []
    for i in range(count):
        out.append(create_rock(
            base.replace(seed=base.seed + i),
            name=f"Rock_{i:03d}", collection=collection, size=size,
            location=(i * spacing, 0.0, 0.0)))
    return out


# ---------------------------------------------------------------------------
# terrain + scatter
# ---------------------------------------------------------------------------

def create_terrain(name=None, collection=None, with_modifier=False):
    """Rebuild the sculpted ground plane, including its painted vertex group.

    The source object is 1837 hand-sculpted vertices carrying a hand-painted
    ``Group`` weight map that drives scatter density. Neither is derivable, so
    both ship as data.
    """
    spec = MESHES.get(TERRAIN_OBJECT)
    if spec is None:
        raise RuntimeError(f"no mesh data for {TERRAIN_OBJECT!r}")
    ob = build_mesh(spec, name=name, collection=collection)
    if with_modifier:
        add_nodes_modifier(ob, _tree(SCATTER_TREE), {}, name="GeometryNodes")
    return ob


def apply_scatter_params(params, tree=None):
    """Push `ScatterParams` onto the interior sockets of the scatter tree.

    Returns a list of problems. It is not empty when the tree's internal layout
    has drifted, and callers should surface it rather than assume success —
    these are unexposed sockets, so nothing else would notice a miss.
    """
    tree = tree or _tree(SCATTER_TREE)
    problems = []
    for fname, (node, index) in params.TARGETS.items():
        val = getattr(params, fname)
        if isinstance(val, tuple):
            val = list(val)
        set_node_input(tree, node, index, val, problems)
    for fname, (node, lo_i, hi_i) in params.RANGE_TARGETS.items():
        val = getattr(params, fname)
        set_node_input(tree, node, lo_i, -val, problems)
        set_node_input(tree, node, hi_i, val, problems)
    return problems


def scatter_rocks(params=None, terrain=None, name=None, collection=None,
                  strict=False, problems=None):
    """Build the full scene: sculpted ground with rocks instanced across it.

    `terrain` may be any mesh object; it needs a vertex group matching
    ``params.density_group`` for density to vary, otherwise density collapses to
    zero wherever the group is absent.

    `problems` may be a list, which receives any parameter that could not be
    applied. With `strict=True` such a failure raises instead. Silence is not
    an option worth offering here: the scatter knobs are unexposed interior
    sockets, so nothing downstream would notice a miss.

    Output is *instances*. Object.to_mesh() cannot see geometry-nodes instances,
    so measuring this needs `evaluate(..., realize=True)`.
    """
    params = params or ScatterParams()
    tree = _tree(SCATTER_TREE)

    found = apply_scatter_params(params, tree)
    if found:
        if strict:
            raise RuntimeError("scatter parameters not applied: "
                               + "; ".join(found))
        if problems is not None:
            problems.extend(found)

    ob = terrain or create_terrain(name=name, collection=collection)
    add_nodes_modifier(ob, tree, {}, name="GeometryNodes")
    return ob


# ---------------------------------------------------------------------------
# evaluation
# ---------------------------------------------------------------------------

def _realize_tree():
    """A tiny Geometry Nodes group that just realizes instances."""
    name = "__realize_instances"
    tree = bpy.data.node_groups.get(name)
    if tree is not None:
        return tree
    tree = bpy.data.node_groups.new(name, "GeometryNodeTree")
    tree.interface.new_socket("Geometry", in_out="INPUT",
                              socket_type="NodeSocketGeometry")
    tree.interface.new_socket("Geometry", in_out="OUTPUT",
                              socket_type="NodeSocketGeometry")
    gi = tree.nodes.new("NodeGroupInput")
    go = tree.nodes.new("NodeGroupOutput")
    rz = tree.nodes.new("GeometryNodeRealizeInstances")
    tree.links.new(gi.outputs[0], rz.inputs[0])
    tree.links.new(rz.outputs[0], go.inputs[0])
    return tree


def evaluate(ob, realize=False, attributes=True):
    """Evaluate `ob`'s modifier stack and summarise the resulting mesh.

    realize
        Append a temporary Realize Instances modifier first. Required for
        anything that outputs instances (``Distribute Rocks`` does), because
        instances are invisible to ``to_mesh()`` and the result would otherwise
        read as an empty mesh.
    """
    import hashlib
    import struct

    temp = None
    if realize:
        temp = ob.modifiers.new("__realize", "NODES")
        temp.node_group = _realize_tree()

    try:
        dg = bpy.context.evaluated_depsgraph_get()
        dg.update()
        ev = ob.evaluated_get(dg)
        me = ev.to_mesh()
        if me is None:
            return {"error": "no mesh"}

        co = [tuple(v.co) for v in me.vertices]
        n = len(co)
        out = {"vertices": n, "edges": len(me.edges),
               "polygons": len(me.polygons),
               "materials": [m.name if m else None for m in me.materials]}
        if n:
            xs, ys, zs = zip(*co)
            out["bbox_min"] = [round(min(a), 6) for a in (xs, ys, zs)]
            out["bbox_max"] = [round(max(a), 6) for a in (xs, ys, zs)]
            out["centroid"] = [round(sum(a) / n, 6) for a in (xs, ys, zs)]
            h = hashlib.sha256()
            for c in co:
                h.update(struct.pack("<3f", *(round(x, 5) for x in c)))
            out["pos_sha256"] = h.hexdigest()[:16]
            # Order-insensitive companion: when this matches but pos_sha256
            # does not, the geometry is right and only the vertex order moved.
            h2 = hashlib.sha256()
            for c in sorted(tuple(round(x, 4) for x in p) for p in co):
                h2.update(struct.pack("<3f", *c))
            out["pos_sorted_sha256"] = h2.hexdigest()[:16]
        if attributes:
            out["attributes"] = sorted(
                a.name for a in me.attributes if not a.name.startswith("."))
        ev.to_mesh_clear()
        return out
    finally:
        if temp is not None:
            ob.modifiers.remove(temp)


def realize(ob, name=None):
    """Bake `ob`'s evaluated geometry into a new, plain mesh object.

    This is the escape hatch out of the procedural system: the result has no
    modifiers and no dependency on the node trees.
    """
    temp = ob.modifiers.new("__realize", "NODES")
    temp.node_group = _realize_tree()
    try:
        dg = bpy.context.evaluated_depsgraph_get()
        dg.update()
        ev = ob.evaluated_get(dg)
        me = bpy.data.meshes.new_from_object(ev, depsgraph=dg)
    finally:
        ob.modifiers.remove(temp)
    me.name = (name or ob.name) + "_baked"
    out = bpy.data.objects.new(name or (ob.name + "_baked"), me)
    out.matrix_world = ob.matrix_world.copy()
    bpy.context.scene.collection.objects.link(out)
    return out


def parameter_report():
    """What the built trees actually expose, read off the live datablocks.

    Useful as a sanity check that the rebuilt interface matches what
    `RockParams` believes it can set.
    """
    out = {}
    for tname in (ROCK_TREE, SCATTER_TREE, "StorePosition"):
        tree = bpy.data.node_groups.get(tname)
        if tree is None:
            continue
        out[tname] = input_identifiers(tree)
    return out
