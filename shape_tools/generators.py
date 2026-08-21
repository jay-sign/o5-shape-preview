"""One calling convention over seven generators that share none.

``rockgen`` is a stateful facade that creates objects. ``cloud_generator``
attaches a modifier to a mesh *you* supply. ``terrain_generator`` takes three
frozen dataclasses. ``city_api`` is a fluent class over 153 sockets.
``albero_api`` uses aliased socket ids and returns a wrapper. ``buildings`` and
``stgtree`` are packages with preset tables and two build backends each.

:func:`make` absorbs all of it::

    ground = make("terrain", size_x=240, size_y=240, seed=7, mountain_height=2.5)
    rock   = make("rock", seed=3, size=1.6)
    birch  = make("tree_stylized", preset="Birch")
    block  = make("building", preset="Building 5", floors=4)

Every object comes back tagged with ``obj["shape_kind"]``, which is how
:func:`bake_for_export` later knows which ones emit instances and must be
realized before glTF export.
"""

from __future__ import annotations

import dataclasses
import json
from pathlib import Path
from typing import Any, Sequence

import bpy

from . import registry, scene

#: Re-exported from :mod:`registry`, which owns them so that the bpy-free half of
#: the library can name the same assets.
TERRAIN_ASSETS = registry.TERRAIN_ASSETS
BUILDING_TEXTURES = registry.BUILDING_TEXTURES


# ---------------------------------------------------------------------------
# helpers
# ---------------------------------------------------------------------------


def _split_by_dataclass(params: dict[str, Any], *classes) -> tuple[dict, ...]:
    """Route loose keywords into the dataclasses that declare them.

    Terrain and cloud take several config dataclasses; making the caller know
    which field lives on which one is exactly the friction this layer exists to
    remove.
    """
    buckets: list[dict[str, Any]] = [{} for _ in classes]
    fields = [{f.name for f in dataclasses.fields(c)} for c in classes]
    leftover: dict[str, Any] = {}
    for key, value in params.items():
        for index, names in enumerate(fields):
            if key in names:
                buckets[index][key] = value
                break
        else:
            leftover[key] = value
    return (*buckets, leftover)


def _reject(kind: str, leftover: dict[str, Any], *classes) -> None:
    if not leftover:
        return
    known = sorted({f.name for c in classes for f in dataclasses.fields(c)})
    raise TypeError(
        f"make({kind!r}) got unknown parameter(s) {', '.join(sorted(leftover))}. "
        f"Known: {', '.join(known)}."
    )


def _tag(obj: bpy.types.Object, kind: str, params: dict[str, Any]) -> bpy.types.Object:
    obj["shape_kind"] = kind
    obj["shape_params"] = json.dumps(params, default=str)
    return obj


def _finish(
    obj: bpy.types.Object,
    kind: str,
    params: dict[str, Any],
    *,
    name: str | None,
    location: Sequence[float] | None,
    scale: float | Sequence[float] | None,
    collection: bpy.types.Collection | None,
) -> bpy.types.Object:
    """Apply the uniform object-level settings every adapter shares."""
    if name:
        obj.name = name
    if location is not None:
        obj.location = tuple(location)
    if scale is not None:
        obj.scale = (float(scale),) * 3 if isinstance(scale, (int, float)) else tuple(scale)
    if collection is not None and collection not in tuple(obj.users_collection):
        scene.move_to(obj, collection)
    return _tag(obj, kind, params)


def _texture_dir(explicit: str | Path | None, default: Path) -> str | None:
    """Use the caller's directory, else the unpacked one, else None (stand-ins)."""
    if explicit:
        return str(explicit)
    return str(default) if default.is_dir() else None


# ---------------------------------------------------------------------------
# adapters
# ---------------------------------------------------------------------------


def _make_rock(params, *, name, collection, preset):
    rockgen = registry.load("rock")
    if preset:
        raise TypeError("make('rock') has no presets; vary seed= instead.")
    return rockgen.rock(name=name or "Rock", collection=collection, **params)


def _make_tree_stylized(params, *, name, collection, preset):
    stgtree = registry.load("tree_stylized")
    texture_dir = params.pop("texture_dir", None)
    wind = params.pop("wind", None)

    # Resolve ambiguous or common top-level parameters
    if "seed" in params:
        s = int(params.pop("seed"))
        params.setdefault("branches.seed", s)
        params.setdefault("leaves.seed", s + 7)

    if "height" in params:
        params.setdefault("trunk.height", float(params.pop("height")))

    if preset:
        gen = stgtree.Generator.from_preset(preset, name=name or str(preset))
    else:
        # display_blocks defaults False, but 7 of the 9 tree presets set it True and
        # it is what stops you seeing straight through the canopy. Off-preset trees
        # otherwise look thin for no reason the caller can see.
        params.setdefault("display_blocks", True)
        gen = stgtree.tree(name=name or "Tree")
    if params:
        gen.set(**params)
    obj = gen.build(collection=collection, texture_dir=texture_dir)
    if wind:
        gen.add_wind(**(wind if isinstance(wind, dict) else {}))
    return obj


def _make_tree_albero(params, *, name, collection, preset):
    albero = registry.load("tree_albero")
    if preset is None and "preset" in params:
        preset = params.pop("preset")
    if "seed" in params:
        params.setdefault("branch_seed", int(params.pop("seed")))
    if "trunk_radius" in params:
        tr = float(params.pop("trunk_radius"))
        params.setdefault("trunk_radius_bottom", tr)
        params.setdefault("trunk_radius_top", tr * 0.5)
    params.pop("scale", None)  # scale is handled by make() at object level
    params.pop("taper", None)
    height = params.pop("height", 17.3)
    bark = params.pop("bark_material", None)
    leaf = params.pop("leaf_material", None)
    tree = albero.create_tree(
        name=name or "Albero",
        height=height,
        preset=preset if preset is not None else "Tree_01",
        parameters=params or None,
        bark_material=bark,
        leaf_material=leaf,
        collection=collection,
    )
    return tree.object


def _make_building(params, *, name, collection, preset):
    buildings = registry.load("building")
    floors = params.pop("floors", 3)
    mesh = params.pop("mesh", False)
    realize = params.pop("realize", False)
    params["texture_dir"] = _texture_dir(params.pop("texture_dir", None), BUILDING_TEXTURES)

    if preset is None:
        # The off-preset path: any rectangular footprint, which the source file
        # cannot express (it has 29 fixed footprints, all 1x1 or 2x1).
        box_keys = ("width", "depth", "bay", "panel", "material")
        box = {k: params.pop(k) for k in box_keys if k in params}
        gen = buildings.BuildingGenerator.box(floors=floors, **box)
        for key, value in params.items():
            setattr(gen, key, value)
        return (
            gen.build_mesh(name=name or "Building", collection=collection)
            if mesh
            else gen.build(name=name or "Building", collection=collection, realize=realize)
        )

    return buildings.build(
        preset, floors=floors, mesh=mesh, name=name, collection=collection,
        realize=realize, **params,
    )


def _make_terrain(params, *, name, collection, preset):
    tg = registry.load("terrain")
    if preset:
        raise TypeError("make('terrain') has no presets; set seed/scale/mountain_height.")

    asset_dir = params.pop("asset_dir", None) or TERRAIN_ASSETS
    replace = params.pop("replace", True)
    config_kw, material_kw, leftover = _split_by_dataclass(
        params, tg.TerrainConfig, tg.TerrainMaterialConfig
    )
    _reject("terrain", leftover, tg.TerrainConfig, tg.TerrainMaterialConfig)

    return tg.create_terrain_object(
        tg.TerrainConfig(**config_kw),
        tg.TerrainTexturePaths.from_directory(asset_dir),
        tg.TerrainMaterialConfig(**material_kw),
        name or "Terrain",
        collection=collection,
        replace=replace,
    )


def _make_cloud(params, *, name, collection, preset):
    cg = registry.load("cloud")
    if preset:
        raise TypeError("make('cloud') has no presets; shape the host mesh instead.")

    host = params.pop("host", None)
    radius = params.pop("radius", 6.0)
    subdivisions = params.pop("subdivisions", 3)
    stretch = params.pop("stretch", (1.0, 1.0, 0.55))

    cloud_kw, leftover = _split_by_dataclass(params, cg.CloudParameters)
    _reject("cloud", leftover, cg.CloudParameters)

    if host is None:
        # The generator takes the silhouette of whatever mesh it is given, so the
        # host is a real parameter: a squashed ico-sphere reads as a puff, a long
        # subdivided box reads as a bank of stratus.
        mesh = bpy.data.meshes.new(f"{name or 'Cloud'} Host")
        host = bpy.data.objects.new(name or "Cloud", mesh)
        (collection or bpy.context.scene.collection).objects.link(host)
        bpy.context.view_layer.objects.active = host
        import bmesh

        bm = bmesh.new()
        bmesh.ops.create_icosphere(bm, subdivisions=subdivisions, radius=radius)
        bm.to_mesh(mesh)
        bm.free()
        host.scale = tuple(stretch)
    elif host.type != "MESH":
        raise TypeError(
            f"make('cloud', host=...) needs a MESH object, got {host.type!r}. "
            f"The cloud generator displaces geometry you supply."
        )

    cg.add_cloud_modifier(host, cg.CloudParameters(**cloud_kw))
    return host


def _make_city(params, *, name, collection, preset):
    city_api = registry.load("city")
    if preset:
        raise TypeError("make('city') has no presets; use blocks/block_size and .set().")

    blocks = params.pop("blocks", (3, 3))
    block_size = params.pop("block_size", 80.0)
    jitter = params.pop("jitter", 0.0)
    seed = params.pop("seed", 1)

    city = city_api.City.grid(
        blocks=blocks, block_size=block_size, jitter=jitter, seed=seed,
        name=name or "City", **params,
    )
    return city.object


_ADAPTERS = {
    "rock": _make_rock,
    "tree_stylized": _make_tree_stylized,
    "tree_albero": _make_tree_albero,
    "building": _make_building,
    "terrain": _make_terrain,
    "cloud": _make_cloud,
    "city": _make_city,
}


# ---------------------------------------------------------------------------
# public entry point
# ---------------------------------------------------------------------------


def make(
    kind: str,
    *,
    name: str | None = None,
    location: Sequence[float] | None = (0.0, 0.0, 0.0),
    scale: float | Sequence[float] | None = None,
    collection: bpy.types.Collection | str | None = None,
    preset: str | None = None,
    **params: Any,
) -> bpy.types.Object:
    """Build one object from any generator.

    Args:
        kind: One of ``rock, tree_stylized, tree_albero, building, terrain,
            cloud, city``. See ``registry.describe(kind)`` for that generator's
            real parameters and quirks.
        name: Object name. Defaults to something sensible per kind.
        location: World position, applied after the build so it is always
            honoured (some generators bake their own placement).
        scale: Uniform float or a 3-tuple.
        collection: Collection or collection name to put the object in.
        preset: Preset name where the generator has them - ``building``
            (Building 1-29), ``tree_stylized`` (Birch, ...), ``tree_albero``
            (Tree_00-Tree_10). Passing one to a generator without presets is an
            error rather than a silent no-op.
        **params: Generator-specific parameters, routed for you.

    Returns:
        The created object, tagged with ``obj["shape_kind"]``.
    """
    spec = registry.spec(kind)
    if isinstance(collection, str):
        collection = scene.ensure_collection(collection)
    # Several generators fall back to bpy.context.collection, which is None in a
    # headless bpy whose collections have just been cleared. Always hand them one.
    collection = collection or bpy.context.scene.collection
    if preset and spec.presets and preset not in spec.presets:
        # 1. Try case-insensitive or space/underscore normalization
        preset_clean = str(preset).strip().replace("-", "_").replace(" ", "_").lower()
        matched = next(
            (p for p in spec.presets if p.lower() == str(preset).strip().lower() or p.lower().replace(" ", "_") == preset_clean),
            None,
        )
        # 2. For numeric presets (e.g. tree_albero Tree_1 -> Tree_01)
        if not matched and kind == "tree_albero":
            digits = "".join(c for c in str(preset) if c.isdigit())
            if digits:
                try:
                    val = int(digits)
                    cand = f"Tree_{val:02d}"
                    if cand in spec.presets:
                        matched = cand
                except ValueError:
                    pass
        # 3. For building presets (e.g. Building 1 -> Building 01)
        if not matched and kind == "building":
            digits = "".join(c for c in str(preset) if c.isdigit())
            if digits:
                try:
                    val = int(digits)
                    cand = f"Building {val:02d}" if f"Building {val:02d}" in spec.presets else f"Building {val}"
                    if cand in spec.presets:
                        matched = cand
                except ValueError:
                    pass

        if matched:
            preset = matched
        else:
            import difflib

            near = difflib.get_close_matches(str(preset), spec.presets, n=3, cutoff=0.3)
            raise ValueError(
                f"{kind!r} has no preset {preset!r}."
                + (f" Did you mean {' or '.join(near)}?" if near else "")
                + f" Choices: {', '.join(spec.presets)}"
            )

    requested = dict(params)
    adapter = _ADAPTERS[kind]
    obj = adapter(dict(params), name=name, collection=collection, preset=preset)
    if preset:
        requested["preset"] = preset
    return _finish(
        obj, kind, requested,
        name=name, location=location, scale=scale, collection=collection,
    )


# ---------------------------------------------------------------------------
# the extras that are not "one object from parameters"
# ---------------------------------------------------------------------------


def rock_field(
    ground: bpy.types.Object | None = None,
    *,
    name: str = "Rock Field",
    collection: bpy.types.Collection | str | None = None,
    **params: Any,
) -> bpy.types.Object:
    """Poisson-scattered rocks over ``ground`` (or the generator's own terrain).

    Far cheaper than N calls to ``make('rock')`` because it is one graph. The
    knobs are interior nodes verified on write, so a typo raises instead of
    being ignored.
    """
    rockgen = registry.load("rock")
    if isinstance(collection, str):
        collection = scene.ensure_collection(collection)
    obj = rockgen.scatter(ground=ground, name=name, collection=collection, strict=True, **params)
    return _tag(obj, "rock_field", params)


def rock_terrain(
    *,
    name: str = "Rock Terrain",
    collection: bpy.types.Collection | str | None = None,
) -> bpy.types.Object:
    """The sculpted terrain patch that ships with the rock generator, weights intact."""
    rockgen = registry.load("rock")
    if isinstance(collection, str):
        collection = scene.ensure_collection(collection)
    return _tag(rockgen.terrain(name=name, collection=collection), "rock_terrain", {})


def city_of(obj: bpy.types.Object):
    """Get the fluent ``City`` wrapper back for an object made by ``make('city')``.

    ``make`` returns a plain object for uniformity; the city's 153 parameters and
    per-block edits live on the wrapper.
    """
    return registry.load("city").City.wrap(obj)


def instance(
    source: bpy.types.Object,
    location: Sequence[float] = (0.0, 0.0, 0.0),
    *,
    name: str | None = None,
    rotation: Sequence[float] = (0.0, 0.0, 0.0),
    scale: float | Sequence[float] = 1.0,
    collection: bpy.types.Collection | str | None = None,
) -> bpy.types.Object:
    """Share ``source``'s geometry at a new transform - no re-evaluation.

    The right way to get a hundred trees. ``make('tree_albero')`` rebuilds a
    ten-tree node closure on every call (~16 s); this costs nothing.

    Visibility is deliberately *not* inherited. The intended pattern is to build
    one prototype, hide it from rendering so it does not drag the auto-framed
    camera out to wherever it is parked, and instance it - and
    ``Object.copy()`` copies ``hide_render``, so inheriting it would make every
    copy silently invisible. A copy was asked for in order to be seen.
    """
    copy = source.copy()  # shares the data-block, does not duplicate geometry
    copy.name = name or f"{source.name}_inst"
    copy.hide_render = False
    copy.hide_viewport = False
    copy.location = tuple(location)
    copy.rotation_euler = tuple(rotation)
    copy.scale = (float(scale),) * 3 if isinstance(scale, (int, float)) else tuple(scale)
    if isinstance(collection, str):
        collection = scene.ensure_collection(collection)
    (collection or bpy.context.scene.collection).objects.link(copy)
    return copy


def bake_for_export(objects: Sequence[bpy.types.Object] | None = None) -> list[bpy.types.Object]:
    """Realize every tagged object whose generator glTF cannot carry.

    Instanced output (``building``, ``city``) exports as nothing; volumes
    (``cloud``) export as nothing and are removed. Call once before
    :func:`shape_tools.scene.export_glb`.
    """
    targets = list(objects) if objects is not None else list(bpy.context.scene.objects)
    baked: list[bpy.types.Object] = []
    for obj in targets:
        kind = obj.get("shape_kind")
        if not kind or kind not in registry.SPECS:
            continue
        if not registry.spec(kind).emits_instances:
            continue
        if kind == "cloud":
            continue  # a volume has no mesh to bake; leave it for the caller to decide
        replacement = scene.bake(obj, kind=kind, name=f"{obj.name}_baked")
        replacement["shape_kind"] = kind
        replacement.matrix_world = obj.matrix_world.copy()
        bpy.data.objects.remove(obj, do_unlink=True)
        baked.append(replacement)
    return baked


__all__ = [
    "make", "rock_field", "rock_terrain", "city_of", "instance", "bake_for_export",
    "TERRAIN_ASSETS", "BUILDING_TEXTURES",
]
