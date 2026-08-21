"""
Rebuild the node group library from the baked IR.

This is the part that makes the package independent of the original file.  The
26 node groups -- 2 generators, 7 Geometry Nodes helpers, 15 shader groups, and
2 standalone user-facing assets -- are recreated node for node, socket for
socket, link for link, from ``data/stg_ir.json.gz``.

Rebuilding rather than re-authoring is a deliberate choice.  The graphs contain
things there is no point paraphrasing by hand -- a 37-node SDF remesh, Float
Curve mappings with hand-placed control points, a 108-node leaf shader -- and
replaying the captured description reproduces them exactly, including the
author's frame layout and node positions.  The readable API lives one layer up,
in :mod:`stgtree.params` and :mod:`stgtree.generator`.

    >>> from stgtree import nodegroups
    >>> tree = nodegroups.ensure("Stylized Tree Generator GN")
    >>> len(tree.nodes), len(tree.links)
    (313, 371)

Order matters and is circular: ``Set Material`` nodes inside the generators
reference ``noShadows``/``opaqueShadows``, while the leaf materials wrap shader
node groups.  The cycle breaks because the two directions need different things
-- a Set Material node needs only the material datablock, a material's Group node
needs the group's sockets -- so the rebuild goes: group shells, bare materials,
group contents deepest-first, then material contents.
"""
from __future__ import annotations

import os
from typing import Iterable

import bpy

from . import data_io
from .blendkit_bridge import RebuildReport, populate_node_tree, rebuild_material

__all__ = ["ensure", "ensure_library", "dependencies", "dependency_order",
           "group_names", "is_built", "clear", "last_report", "socket_map",
           "translate"]

_last_report: RebuildReport | None = None


# --------------------------------------------------------------------------------------
# dependency graph
# --------------------------------------------------------------------------------------

def group_names() -> list[str]:
    """Every node group in the baked library."""
    return sorted(data_io.load_ir()["node_groups"])


def _direct_deps(spec: dict) -> set[str]:
    out = set()
    for node in spec.get("nodes", []):
        nt = (node.get("properties") or {}).get("node_tree")
        if isinstance(nt, dict) and nt.get("name"):
            out.add(nt["name"])
    return out


def material_deps() -> set[str]:
    """
    Shader node groups the 31 materials reference, transitively.

    The leaf and bark materials are thin wrappers -- ``leaves01`` is 19 nodes
    around a 108-node ``Tree Leaves Shader 01 (Custom)`` group -- so rebuilding
    materials without these leaves every one of them broken.
    """
    ir = data_io.load_ir()
    groups = ir["node_groups"]
    direct: set[str] = set()
    for mspec in (ir.get("materials") or {}).values():
        direct |= _direct_deps(mspec.get("node_tree") or {})
    out = set(direct) & set(groups)
    for name in list(out):
        out |= dependencies(name)
    return out


def dependencies(name: str, *, transitive: bool = True) -> set[str]:
    """Node groups *name* needs, not counting itself."""
    ir = data_io.load_ir()
    groups = ir["node_groups"]
    if name not in groups:
        raise KeyError(f"unknown node group {name!r}")
    seen: set[str] = set()
    stack = list(_direct_deps(groups[name]))
    while stack:
        dep = stack.pop()
        if dep in seen or dep not in groups:
            continue
        seen.add(dep)
        if transitive:
            stack.extend(_direct_deps(groups[dep]))
    return seen


def dependency_order(names: "Iterable[str] | None" = None) -> list[str]:
    """
    *names* plus everything they need, deepest dependency first.

    Only used for reporting -- the shells-first rebuild does not actually need a
    topological order -- but it makes the structure visible and lets
    :func:`ensure` rebuild a subtree without touching the rest.
    """
    ir = data_io.load_ir()
    groups = ir["node_groups"]
    wanted = list(groups) if names is None else list(names)
    out: list[str] = []
    state: dict[str, int] = {}

    def visit(n: str) -> None:
        if state.get(n) == 2 or n not in groups:
            return
        if state.get(n) == 1:      # a cycle would be a corrupt file, not a design
            return
        state[n] = 1
        for dep in sorted(_direct_deps(groups[n])):
            visit(dep)
        state[n] = 2
        out.append(n)

    for n in wanted:
        visit(n)
    return out


# --------------------------------------------------------------------------------------
# images
# --------------------------------------------------------------------------------------

def _ensure_images(names: "Iterable[str] | None", report: RebuildReport,
                   texture_dir: str | None) -> dict[str, str]:
    """
    Make the image datablocks the shaders reference exist.

    The originals were packed inside the .blend; ``blendkit unpack`` wrote the
    packed bytes out verbatim (rather than re-encoding through ``Image.save``)
    and they ship in ``stgtree/textures``, so the real leaf art is available.
    Anything missing becomes a flat grey placeholder so graphs stay complete.
    """
    ir = data_io.load_ir()
    records = ir.get("images") or {}
    wanted = list(records) if names is None else [n for n in names if n in records]
    search = texture_dir or data_io.TEXTURE_DIR
    status: dict[str, str] = {}

    for name in wanted:
        spec = records[name]
        if name in bpy.data.images:
            status[name] = "existing"
            continue

        # prefer the bundled copy: deterministic, and the bytes are the originals
        path = os.path.join(search, name)
        if not os.path.isfile(path):
            base = os.path.basename((spec.get("filepath") or "").replace("\\", "/"))
            if base:
                cand = os.path.join(search, base)
                path = cand if os.path.isfile(cand) else path

        img = None
        if os.path.isfile(path):
            try:
                img = bpy.data.images.load(path, check_existing=True)
                img.name = name
                status[name] = "bundled"
            except Exception as exc:                       # pragma: no cover
                report.warn(f"image {name!r}: {path} would not load ({exc})")

        if img is None:
            size = spec.get("size") or [1024, 1024]
            img = bpy.data.images.new(name, width=int(size[0]) or 1024,
                                      height=int(size[1]) or 1024,
                                      alpha=spec.get("alpha_mode") != "NONE")
            img.generated_color = (0.5, 0.5, 0.5, 1.0)
            status[name] = "placeholder"
            report.warn(f"image {name!r}: not bundled, using a placeholder")

        for attr, value in (("colorspace", spec.get("colorspace")),
                            ("source", spec.get("source"))):
            if not value:
                continue
            try:
                if attr == "colorspace":
                    img.colorspace_settings.name = value
                else:
                    img.source = value
            except Exception:
                pass
        if spec.get("alpha_mode"):
            try:
                img.alpha_mode = spec["alpha_mode"]
            except Exception:
                pass
    return status


# --------------------------------------------------------------------------------------
# rebuild
# --------------------------------------------------------------------------------------

def is_built(name: str) -> bool:
    """True when the group exists and has been populated (not just a shell)."""
    tree = bpy.data.node_groups.get(name)
    return tree is not None and len(tree.nodes) > 0


def ensure(name: str, **kwargs):
    """
    Make one node group exist, along with everything it needs, and return it.

    Cheap to call repeatedly: groups that are already populated are left alone.
    """
    ensure_library([name], **kwargs)
    return bpy.data.node_groups[name]


def ensure_library(names: "Iterable[str] | None" = None, *,
                   materials: bool = True,
                   images: bool = True,
                   texture_dir: str | None = None,
                   force: bool = False) -> RebuildReport:
    """
    Rebuild the library into the current .blend.

    *names* limits the work to those groups plus their dependencies; the default
    builds all 26.  Existing populated groups are skipped unless *force*.

    Returns a :class:`RebuildReport`; ``report.warnings`` is empty on a clean
    rebuild, and any entry means some property of the source file did not survive
    -- worth reading rather than ignoring.
    """
    global _last_report
    report = RebuildReport()
    ir = data_io.load_ir()
    specs = ir["node_groups"]

    requested = list(specs) if names is None else list(names)
    if materials:
        # the materials are wrappers around shader groups; pull those in too, or
        # every material rebuilds with dangling group nodes
        requested += sorted(material_deps())
    wanted = dependency_order(requested)
    if not wanted:
        _last_report = report
        return report

    # The dependency between groups and materials runs both ways, but not
    # symmetrically: a Set Material node only needs the material *datablock* to
    # exist, while a material's Group node needs the group's *interface* to exist
    # before its links can be made.  So: shells, bare materials, group contents in
    # dependency order, then material contents.

    # 1. empty node group shells
    for name in wanted:
        spec = specs[name]
        if bpy.data.node_groups.get(name) is None:
            try:
                bpy.data.node_groups.new(name, spec["bl_idname"])
            except Exception as exc:                       # pragma: no cover
                report.warn(f"node group {name!r} could not be created ({exc})")

    # 2. bare material datablocks, so Set Material nodes resolve.  Note that a
    #    material created here is *not* empty: bpy.data.materials.new() hands back
    #    a Principled BSDF wired to a Material Output, so "has nodes" is not a
    #    usable test for "already rebuilt".  Remember which ones we made instead.
    mspecs = (ir.get("materials") or {}) if materials else {}
    fresh: set[str] = set()
    for mname in mspecs:
        if mname not in bpy.data.materials:
            bpy.data.materials.new(mname)
            fresh.add(mname)

    # 3. images the shaders sample
    if images:
        _ensure_images(None, report, texture_dir)

    # 4. group contents, deepest dependency first, so a parent's Group nodes
    #    always find a populated interface underneath them
    for name in wanted:
        tree = bpy.data.node_groups.get(name)
        if tree is None:
            continue
        if is_built(name) and not force:
            continue
        populate_node_tree(tree, specs[name], report)
        report.node_groups.append(name)

    # 5. material contents, now that every shader group has its sockets
    for mname, mspec in mspecs.items():
        if mname not in fresh and not force:
            continue          # pre-existing in this file; leave the user's copy alone
        rebuild_material(mspec, report)        # appends to report.materials itself

    _last_report = report
    return report


def clear(names: "Iterable[str] | None" = None) -> int:
    """
    Remove rebuilt node groups from the current file.  Returns how many went.

    Groups still used by an object's modifier are left in place -- Blender would
    keep them alive anyway.
    """
    ir = data_io.load_ir()
    targets = list(ir["node_groups"]) if names is None else list(names)
    gone = 0
    for name in targets:
        tree = bpy.data.node_groups.get(name)
        if tree is None or tree.users:
            continue
        bpy.data.node_groups.remove(tree)
        gone += 1
    return gone


def last_report() -> "RebuildReport | None":
    """The report from the most recent :func:`ensure_library` call."""
    return _last_report


# --------------------------------------------------------------------------------------
# socket identifiers
# --------------------------------------------------------------------------------------

def socket_map(name: str) -> dict[str, str]:
    """
    ``{source_identifier: live_identifier}`` for one rebuilt group.

    A Geometry Nodes modifier is indexed by socket *identifier* --
    ``mod["Input_2"] = 9.5`` -- and those identifiers cannot be reproduced.
    ``interface.new_socket()`` hands out its own (``Socket_0``, ``Socket_1``, ...)
    and :attr:`identifier` is read-only afterwards, so a group rebuilt by any
    means keeps its shape but not its keys.  The source file was authored in
    Blender 4.2, where they came out ``Input_2``/``Socket_0``; today's API would
    never produce those names.

    Interface *order* is preserved exactly, so position is a faithful bridge.
    This zips the two together and checks name, socket type and direction agree at
    every position before trusting it, which is what makes
    :meth:`~stgtree.params.ParamSet.to_overrides` -- keyed by the identifiers the
    original file used -- still land on the right sockets.
    """
    ir = data_io.load_ir()
    spec = ir["node_groups"].get(name)
    if spec is None:
        raise KeyError(f"unknown node group {name!r}")
    tree = bpy.data.node_groups.get(name)
    if tree is None:
        raise KeyError(f"node group {name!r} is not built; call ensure() first")

    want = spec.get("interface") or []
    live = list(tree.interface.items_tree)
    if len(live) != len(want):
        raise RuntimeError(
            f"{name}: interface has {len(live)} items, the source had {len(want)}; "
            f"cannot map socket identifiers by position")

    out: dict[str, str] = {}
    for lv, wt in zip(live, want):
        if wt.get("item_type") == "PANEL":
            continue
        if (lv.name, getattr(lv, "socket_type", None), getattr(lv, "in_out", None)) != \
                (wt.get("name"), wt.get("socket_type"), wt.get("in_out")):
            raise RuntimeError(
                f"{name}: interface item {lv.name!r} does not match the source's "
                f"{wt.get('name')!r}; cannot map socket identifiers by position")
        src = wt.get("identifier")
        if src:
            out[src] = lv.identifier
    return out


def translate(name: str, overrides: dict) -> dict:
    """
    Rekey ``{'Input_2': 9.5}`` from the source's identifiers to this file's.

    Unknown keys pass through untouched, so a caller who already knows a live
    identifier can use it directly.
    """
    mapping = socket_map(name)
    return {mapping.get(k, k): v for k, v in overrides.items()}

