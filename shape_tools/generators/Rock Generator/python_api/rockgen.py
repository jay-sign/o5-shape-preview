"""Procedural rock generator — the whole thing behind one small module.

This is the front door. Everything below it (``rock_generator`` for the
extracted data, ``blendnodes`` for the generic rebuild runtime) is
implementation detail you do not need to touch.

``Rock_GN.blend`` is not required at runtime, and is never opened. The node
trees, materials, scene render state and the sculpted terrain with its
hand-painted density weights all ship as generated Python data.

Quick start::

    import rockgen

    rock = rockgen.rock(seed=6)          # one rock, still procedural
    print(rockgen.measure(rock))         # {'vertices': 24578, ...}
    rockgen.save("rocks.blend")

The library builds itself on first use, so there is no setup call to forget.
Geometry stays procedural — read it with :func:`measure`, freeze it with
:func:`bake`.

Parameters are plain keywords. The nine that ``Rock_GN`` exposes::

    rockgen.rock(seed=12, slice_strength=3.0, cut_radius=2.0,
                 cut_distance_min=1.3, cut_subdivisions=1,
                 slice_scale=(0.5, 0.5, 1.5), voronoi_scale=(0.5, 0.5, 1.0),
                 material="RockGen")

Defaults reproduce the source file exactly. With no arguments at all,
:func:`rock` is checksum-identical to the ``Rock_GN`` object in the .blend.
"""

import os
import sys

# Make the sibling packages importable however this module was reached, so
# `import rockgen` works from a script in any directory.
_HERE = os.path.dirname(os.path.abspath(__file__))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)

import bpy  # noqa: E402

from rock_generator import api as _api  # noqa: E402
from rock_generator.params import RockParams, ScatterParams  # noqa: E402

__all__ = ["rock", "variants", "scatter", "terrain", "measure", "bake",
           "reset", "save", "setup", "parameters",
           "RockParams", "ScatterParams"]

_ready = False


# ---------------------------------------------------------------------------
# library
# ---------------------------------------------------------------------------

def setup(scene=True, force=False):
    """Build the node groups, materials and scene state. Idempotent.

    Called automatically by everything else in this module, so you only need it
    directly to control ``scene`` — pass False to leave the current scene's
    render settings alone instead of adopting the source file's Cycles/2048px
    configuration.
    """
    global _ready
    if _ready and not force:
        return
    _api.ensure_library(scene=scene)
    _ready = True


def reset(scene=True):
    """Wipe to an empty file and rebuild the library from scratch.

    Handy in a REPL or a test: guarantees you are looking at Python-built
    datablocks and not leftovers from an opened .blend.
    """
    global _ready
    bpy.ops.wm.read_homefile(use_empty=True)
    _ready = False
    setup(scene=scene)


# ---------------------------------------------------------------------------
# making rocks
# ---------------------------------------------------------------------------

def rock(name="Rock", location=None, scale=None, size=2.0, exact=True,
         collection=None, **params):
    """Create one procedural rock and return the object.

    Keyword parameters are the ``Rock_GN`` sockets; see the module docstring.
    Unknown names raise rather than being silently dropped.

    location, scale
        Override the object transform. Left None, the source object's own
        transform is kept. Geometry Nodes runs in object-local space, so these
        reposition the rock without reshaping it.
    size
        Edge length of the input cube. The cube is only a starting hull — it
        gets subdivided to level 5 and reshaped — but its size still scales the
        cut stage, so this rescales the whole rock rather than adding detail.
    exact
        Use the input hull lifted from the source file, giving checksum-identical
        output. Ignored when ``size`` is non-default, since the hull must then
        be generated.
    """
    setup()
    return _api.create_rock(_params(params), name=name, collection=collection,
                            size=size, location=location, scale=scale,
                            exact_input=exact)


def variants(count, spacing=3.0, size=1.0, collection=None, **params):
    """Create ``count`` rocks differing only by seed, laid out in a row.

    The quickest way to see what the seed actually does. This also mirrors what
    ``Distribute Rocks`` does internally to fill its instance library.
    """
    setup()
    return _api.rock_variants(count, base=_params(params), spacing=spacing,
                              size=size, collection=collection)


# ---------------------------------------------------------------------------
# the full scene
# ---------------------------------------------------------------------------

def terrain(name=None, collection=None):
    """Rebuild the sculpted ground plane, including its painted vertex group.

    1837 hand-sculpted vertices carrying the hand-painted ``Group`` weight map
    that modulates scatter density. Neither is procedurally derivable, so both
    ship as data.
    """
    setup()
    return _api.create_terrain(name=name, collection=collection)


def scatter(ground=None, name=None, collection=None, strict=True, **params):
    """Build the full scene: sculpted ground with rocks scattered across it.

    Keyword parameters are :class:`ScatterParams` fields — ``variants``,
    ``point_distance_min``, ``point_seed``, ``scale_min``/``scale_max``,
    ``tilt``, ``spin`` and friends. Unlike the rock sockets these are *interior*
    nodes of the tree, addressed by node name and socket index, so they can fail
    to apply if the tree layout drifts. ``strict=True`` (the default) raises on
    that rather than letting it pass unnoticed.

    Note this returns *instances*. ``measure`` and ``bake`` handle that for you;
    a bare ``to_mesh()`` would read as empty.

    Cost warning: ``variants`` runs a full rock evaluation per iteration, and
    the default of 32 produces ~2.2M vertices. Drop it to 4–8 while iterating.
    """
    setup()
    unknown = set(params) - {f.name for f in _fields(ScatterParams)}
    if unknown:
        raise TypeError(f"unknown scatter parameter(s): {sorted(unknown)}")
    sp = ScatterParams().replace(**params) if params else ScatterParams()
    return _api.scatter_rocks(sp, terrain=ground, name=name,
                              collection=collection, strict=strict)


# ---------------------------------------------------------------------------
# reading results back
# ---------------------------------------------------------------------------

def measure(ob, realize=None):
    """Evaluate ``ob``'s modifiers and return a summary dict.

    Includes vertex/edge/face counts, bounding box, centroid, the named
    attributes present, and two position checksums: ``pos_sha256`` (order
    sensitive) and ``pos_sorted_sha256``. When the sorted hash matches but the
    plain one does not, the geometry is right and only vertex order moved.

    ``realize`` defaults to auto-detect: instance-producing objects get a
    temporary Realize Instances pass so they do not read as empty.
    """
    if realize is None:
        realize = _makes_instances(ob)
    return _api.evaluate(ob, realize=realize)


def bake(ob, name=None):
    """Freeze ``ob``'s evaluated geometry into a plain mesh object.

    The escape hatch out of the procedural system: the result carries no
    modifiers and no dependency on the node trees, so it survives being
    exported or handed to something that does not know about Geometry Nodes.
    """
    return _api.realize(ob, name=name)


def parameters():
    """What the built trees actually expose, read off the live datablocks.

    A sanity check that the rebuilt interfaces match what the parameter classes
    believe they can set.
    """
    setup()
    return _api.parameter_report()


def save(filepath):
    """Write the current state to a .blend. Returns the absolute path."""
    path = os.path.abspath(filepath)
    bpy.ops.wm.save_as_mainfile(filepath=path)
    return path


# ---------------------------------------------------------------------------
# internals
# ---------------------------------------------------------------------------

def _fields(cls):
    import dataclasses
    return dataclasses.fields(cls)


def _params(kw):
    """Turn loose keywords into RockParams, rejecting unknown names."""
    if not kw:
        return RockParams()
    if len(kw) == 1 and isinstance(kw.get("params"), RockParams):
        return kw["params"]
    known = {f.name for f in _fields(RockParams)}
    unknown = set(kw) - known
    if unknown:
        raise TypeError(f"unknown rock parameter(s): {sorted(unknown)}; "
                        f"expected any of {sorted(known)}")
    return RockParams().replace(**kw)


def _makes_instances(ob):
    """True when any Geometry Nodes modifier on ``ob`` can emit instances.

    ``Distribute Rocks`` ends in Instance on Points without realizing, so its
    output is invisible to ``to_mesh()``. Detecting that beats making the caller
    remember which trees realize and which do not.
    """
    for md in ob.modifiers:
        if md.type != "NODES" or md.node_group is None:
            continue
        if _tree_emits_instances(md.node_group):
            return True
    return False


def _tree_emits_instances(tree, _seen=None):
    _seen = _seen if _seen is not None else set()
    if tree.name in _seen:
        return False
    _seen.add(tree.name)
    realizes = False
    instances = False
    for node in tree.nodes:
        idname = node.bl_idname
        if idname == "GeometryNodeRealizeInstances":
            realizes = True
        elif idname in ("GeometryNodeInstanceOnPoints",
                        "GeometryNodeGeometryToInstance",
                        "GeometryNodeCollectionInfo",
                        "GeometryNodeObjectInfo"):
            instances = True
        elif idname == "GeometryNodeGroup" and node.node_tree is not None:
            if _tree_emits_instances(node.node_tree, _seen):
                instances = True
    # A tree that both instances and realizes may still leak instances, so err
    # toward realizing: a redundant realize costs a little time, a missing one
    # silently reports an empty mesh.
    return instances or realizes
