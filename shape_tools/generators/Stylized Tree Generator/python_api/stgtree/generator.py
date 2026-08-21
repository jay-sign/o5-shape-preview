"""
Drive the rebuilt node groups: make an object, set parameters, get geometry.

This is the layer you use.  :mod:`stgtree.nodegroups` puts the reverse-engineered
graphs into the current file and :mod:`stgtree.params` gives their inputs readable
names; a generator ties the two to an object and a modifier.

    >>> from stgtree import TreeGenerator
    >>> gen = TreeGenerator.from_preset("Birch")
    >>> obj = gen.build()
    >>> gen.stats()["verts"]                                  # doctest: +SKIP
    118432
    >>> gen.set(**{"trunk.height": 14.0, "leaves.density": 25}).stats()["verts"]
    ...                                                       # doctest: +SKIP

Nothing here needs the original .blend.  A generator will rebuild whatever part of
the library it needs the first time you call :meth:`build`.

Two notes on how the original objects were set up, both reproduced here:

*   A tree ignores its input geometry -- the trunk is generated from a Curve Line
    inside the graph -- so the source objects are a single vertex.  A *block*
    (bush) does use its input, and the two bush presets ship a 42-vertex
    icosphere, which is bundled.
*   Parameters are pushed by socket identifier, and rebuilt groups get fresh
    identifiers (see :data:`stgtree.quirks.UNREPRODUCIBLE`).
    :func:`stgtree.nodegroups.translate` bridges that, and :meth:`push` calls it.
"""
from __future__ import annotations

from typing import Any, Iterable

import bpy

from . import data_io, nodegroups, presets as _presets
from .blendkit_bridge import rebuild_mesh, RebuildReport
from .params import (BlockParams, ParamSet, PARAM_SETS, TreeParams, WindParams)

__all__ = ["Generator", "TreeGenerator", "BlockGenerator", "build_preset",
           "build_all_presets", "single_vertex_mesh", "bundled_mesh"]

Vec3 = "tuple[float, float, float]"

#: Distinguishes "caller said nothing" from an explicit ``base_mesh=None``, which
#: means "a single vertex, whatever the class default is".
_UNSET = object()


# --------------------------------------------------------------------------------------
# base meshes
# --------------------------------------------------------------------------------------

def single_vertex_mesh(name: str = "STG_point") -> bpy.types.Mesh:
    """
    One vertex at the origin -- what every tree preset feeds the modifier.

    The generator builds its trunk from a Curve Line, so the input geometry is
    never read.  It still has to be a mesh object for the modifier to exist.
    """
    me = bpy.data.meshes.get(name)
    if me is None:
        me = bpy.data.meshes.new(name)
        me.from_pydata([(0.0, 0.0, 0.0)], [], [])
        me.update()
    return me


def bundled_mesh(name: str) -> bpy.types.Mesh:
    """
    One of the base meshes baked into the package, rebuilt vertex for vertex.

    Only two are shipped -- ``Icosphere.001`` and ``Icosphere.004``, the bodies of
    the two bushes -- because they are the only input geometry any preset needs.
    """
    existing = bpy.data.meshes.get(name)
    if existing is not None and len(existing.vertices):
        return existing
    spec = (data_io.load_ir().get("base_meshes") or {}).get(name)
    if spec is None:
        have = sorted((data_io.load_ir().get("base_meshes") or {}))
        raise KeyError(f"{name!r} is not a bundled base mesh; have {have}")
    return rebuild_mesh(spec, RebuildReport(), name=name)


# --------------------------------------------------------------------------------------
# the generator
# --------------------------------------------------------------------------------------

class Generator:
    """
    Base class.  Use :class:`TreeGenerator` or :class:`BlockGenerator`.

    A generator is a parameter set plus the object it drives.  It is safe to
    create one, change parameters, and only then :meth:`build`; and safe to keep
    changing them afterwards, in which case every change is pushed straight to the
    live modifier.
    """

    #: Node group this generator drives.
    TREE: str = ""
    #: Parameter dataclass for that group.
    PARAMS: type[ParamSet] = ParamSet
    #: Default base mesh: a bundled mesh name, or ``None`` for a lone vertex.
    BASE: "str | None" = None
    #: Default object name.
    PREFIX: str = "STG"

    def __init__(self, params: "ParamSet | None" = None, *,
                 name: "str | None" = None,
                 base_mesh: "str | bpy.types.Mesh | None" = _UNSET,
                 location: Vec3 = (0.0, 0.0, 0.0),
                 rotation_euler: Vec3 = (0.0, 0.0, 0.0),
                 scale: "Vec3 | float" = (1.0, 1.0, 1.0),
                 modifier_name: "str | None" = None):
        self.params: ParamSet = params if params is not None else self.PARAMS()
        self.name = name or self.PREFIX
        #: ``None`` means a single vertex; otherwise a mesh, or the name of one in
        #: ``bpy.data.meshes`` or in the bundled base meshes.
        self.base_mesh = self.BASE if base_mesh is _UNSET else base_mesh
        self.location = tuple(location)
        self.rotation_euler = tuple(rotation_euler)
        # A bare number is the obvious way to ask for a uniform scale, and it is what
        # anyone reaching for scale= will try first.
        self.scale = ((float(scale),) * 3 if isinstance(scale, (int, float))
                      else tuple(scale))
        self.modifier_name = modifier_name or self.TREE.replace(" GN", "")
        self._object: "bpy.types.Object | None" = None
        self._extra: list[tuple[str, str, ParamSet]] = []

    def _resolve_base(self) -> bpy.types.Mesh:
        b = self.base_mesh
        if isinstance(b, bpy.types.Mesh):
            return b
        if b is None:
            # Every tree preset fed the modifier a lone vertex under its own name
            # (Vert.017, Vert.018 ...).  One shared mesh is equivalent -- the graph
            # never reads the input -- and saves nine datablocks.
            return single_vertex_mesh()
        existing = bpy.data.meshes.get(b)
        if existing is not None and len(existing.vertices):
            return existing
        return bundled_mesh(b)

    # -- construction ----------------------------------------------------------------
    @classmethod
    def from_preset(cls, which: "str | int" = 0, **kwargs) -> "Generator":
        """
        Build a generator from one of the 12 recovered configurations.

        Dispatches on the preset: asking :class:`TreeGenerator` for a bush preset
        gives you a :class:`BlockGenerator`, because that is what the preset
        drives.  Keyword arguments override what the preset shipped.
        """
        p = _presets.get(which)
        klass = _FOR_TREE.get(p.tree, cls)
        opts: dict[str, Any] = dict(
            name=p.object_name, location=p.location,
            rotation_euler=p.rotation_euler, scale=p.scale,
            modifier_name=p.modifier_name,
            base_mesh=None if p.base_mesh_kind == "single_vertex" else p.base_mesh,
        )
        opts.update(kwargs)
        gen = klass(p.params, **opts)
        gen._extra = list(p.extra_modifiers)
        return gen

    # -- parameters ------------------------------------------------------------------
    def set(self, **dotted: Any) -> "Generator":
        """
        Override parameters and push them if the object exists.  Chainable.

            gen.set(**{"trunk.height": 9.0}).set(leaves_material="leaves05")

        Dotted keys are exact; a bare name works when it is unambiguous across
        sections (``height`` yes, ``width`` no -- three sockets are called Width).
        """
        self.params = self.params.with_(**dotted)
        if self._object is not None:
            self.push()
        return self

    def to_overrides(self) -> dict[str, Any]:
        """Parameters keyed by the *source* file's socket identifiers."""
        return self.params.to_overrides()

    # -- building --------------------------------------------------------------------
    @property
    def object(self) -> bpy.types.Object:
        if self._object is None:
            raise RuntimeError(f"{type(self).__name__}: call build() first")
        return self._object

    @property
    def modifier(self) -> bpy.types.Modifier:
        return self.object.modifiers[self.modifier_name]

    def build(self, *, collection: "bpy.types.Collection | None" = None,
              rebuild: bool = True, images: bool = True,
              texture_dir: "str | None" = None) -> bpy.types.Object:
        """
        Create the object, the modifier and the geometry, and return the object.

        *rebuild* makes the node groups and materials exist first; pass ``False``
        if you have already called :func:`stgtree.nodegroups.ensure_library`
        yourself and want to skip the check.
        """
        if rebuild:
            nodegroups.ensure_library([self.TREE] + [t for _, t, _ in self._extra],
                                      images=images, texture_dir=texture_dir)
        else:
            # ensure_library(only=...) pulls in a tree and its dependencies, not the
            # whole library, so a caller who built a tree and then asks for a bush
            # with rebuild=False has no block graph. Say that, rather than letting a
            # bare KeyError surface from node_groups[] twelve lines down.
            missing = [t for t in [self.TREE] + [t for _, t, _ in self._extra]
                       if t not in bpy.data.node_groups]
            if missing:
                raise RuntimeError(
                    f"rebuild=False but {', '.join(repr(m) for m in missing)} "
                    f"is not in this file. Call stgtree.nodegroups.ensure_library() "
                    f"first, or build with rebuild=True.")

        me = self._resolve_base()
        obj = bpy.data.objects.new(self.name, me)
        obj.location = self.location
        obj.rotation_euler = self.rotation_euler
        obj.scale = self.scale

        target = collection or bpy.context.scene.collection
        target.objects.link(obj)
        self._object = obj

        mod = obj.modifiers.new(self.modifier_name, "NODES")
        mod.node_group = bpy.data.node_groups[self.TREE]
        self.push()

        for mod_name, tree_name, params in self._extra:
            extra = obj.modifiers.new(mod_name, "NODES")
            extra.node_group = bpy.data.node_groups[tree_name]
            _push_into(extra, tree_name, params.to_overrides())
        return obj

    def push(self) -> None:
        """
        Write the current parameters into the live modifier.

        Called by :meth:`build` and :meth:`set`; call it yourself after mutating
        ``gen.params`` in place.
        """
        _push_into(self.modifier, self.TREE, self.to_overrides())

    def add_wind(self, params: "WindParams | None" = None,
                 name: str = "Wind Leaves", **dotted: Any) -> bpy.types.Modifier:
        """
        Stack ``Add Wind Leaves`` on top, as the canonical demo object does.

            gen.add_wind(wind_speed=1.4)             # keyword overrides
            gen.add_wind(WindParams(wind_scale=4))   # or a whole parameter set

        The animation is driven by the scene frame, so nothing moves until the
        frame changes.
        """
        params = params or WindParams()
        if dotted:
            params = params.with_(**dotted)
        nodegroups.ensure(data_io.WIND_GROUP)
        mod = self.object.modifiers.new(name, "NODES")
        mod.node_group = bpy.data.node_groups[data_io.WIND_GROUP]
        _push_into(mod, data_io.WIND_GROUP, params.to_overrides())
        return mod

    # -- output ----------------------------------------------------------------------
    def evaluate(self) -> bpy.types.Mesh:
        """
        Run the graph and return the resulting mesh.

        The mesh is owned by ``bpy.data`` and is *yours* -- delete it with
        ``bpy.data.meshes.remove()`` when you are done, or use :meth:`stats`,
        which cleans up after itself.
        """
        obj = self.object
        dg = bpy.context.evaluated_depsgraph_get()
        return bpy.data.meshes.new_from_object(obj.evaluated_get(dg), depsgraph=dg)

    def stats(self) -> dict[str, Any]:
        """
        Evaluate and report what came out, then throw the mesh away.

        The attribute list is the interesting part: a finished tree carries
        ``UVMap``, ``TreeLeavesGRP``, and the three baked normal fields.
        """
        me = self.evaluate()
        try:
            out = {
                "verts": len(me.vertices),
                "edges": len(me.edges),
                "faces": len(me.polygons),
                "materials": [m.name if m else None for m in me.materials],
                "attributes": sorted(a.name for a in me.attributes),
            }
        finally:
            bpy.data.meshes.remove(me)
        return out

    def realize(self, *, name: "str | None" = None,
                collection: "bpy.types.Collection | None" = None,
                keep_source: bool = True) -> bpy.types.Object:
        """
        Bake the result into a plain mesh object, the way the shipped
        ``STG_presetTreeBlock.001`` was baked.

        Attributes and materials survive, parameters do not -- that is exactly why
        that one shipped object could not be recovered as a preset.  Rotating a
        realized tree also needs ``Object Rotation to Normals``, because the
        normal fields were baked in the rotation the object had; pass through
        :meth:`add_rotation_fix` for that.
        """
        me = self.evaluate()
        me.name = (name or self.name) + "_mesh"
        obj = bpy.data.objects.new(name or (self.name + "_baked"), me)
        obj.matrix_world = self.object.matrix_world.copy()
        (collection or bpy.context.scene.collection).objects.link(obj)
        if not keep_source:
            src = self._object
            self._object = None
            bpy.data.objects.remove(src)
        return obj

    @staticmethod
    def add_rotation_fix(obj: bpy.types.Object,
                         name: str = "Object Rotation to Normals"
                         ) -> bpy.types.Modifier:
        """
        Add the asset that re-rotates baked normal fields.

        Only needed on a :meth:`realize`\\ d object you intend to rotate.
        """
        nodegroups.ensure("Object Rotation to Normals")
        mod = obj.modifiers.new(name, "NODES")
        mod.node_group = bpy.data.node_groups["Object Rotation to Normals"]
        return mod

    def __repr__(self) -> str:
        state = "built" if self._object is not None else "unbuilt"
        return f"{type(self).__name__}({self.name!r}, {state})"


def _push_into(mod: bpy.types.Modifier, tree: str,
               overrides: dict[str, Any]) -> None:
    """Set modifier inputs, rekeying identifiers and resolving material names."""
    for key, value in nodegroups.translate(tree, overrides).items():
        if isinstance(value, str) and key in _material_keys(tree, mod):
            resolved = bpy.data.materials.get(value)
            if resolved is None:
                raise KeyError(
                    f"{tree}: material {value!r} does not exist. Call "
                    f"stgtree.nodegroups.ensure_library() (it rebuilds all 31) or "
                    f"create it yourself.")
            value = resolved
        try:
            mod[key] = value
        except Exception as exc:                            # pragma: no cover
            raise ValueError(f"{tree}: could not set {key} = {value!r} ({exc})") from exc


def _material_keys(tree: str, mod: bpy.types.Modifier) -> set[str]:
    """Live identifiers of this group's Material sockets."""
    if mod.node_group is None:
        return set()
    return {it.identifier for it in mod.node_group.interface.items_tree
            if getattr(it, "socket_type", None) == "NodeSocketMaterial"}


# --------------------------------------------------------------------------------------
# the two concrete generators
# --------------------------------------------------------------------------------------

class TreeGenerator(Generator):
    """
    ``Stylized Tree Generator GN`` -- trunk, branches, twigs, canopy hull, leaves.

    36 parameters in six sections; see :class:`stgtree.params.TreeParams`.
    """
    TREE = data_io.TREE_GROUP
    PARAMS = TreeParams
    BASE = None
    PREFIX = "STG_tree"


class BlockGenerator(Generator):
    """
    ``Stylized Tree Block GN`` -- the canopy alone, grown on the input mesh.

    Used by the two bushes.  Unlike the tree generator this one *does* read its
    input geometry: it subdivides and displaces whatever mesh you give it, then
    scatters leaves over the result.  The default base mesh is the 42-vertex
    icosphere the bushes shipped with, but any mesh works -- that is the easy way
    to a canopy that is not a blob.
    """
    TREE = data_io.BLOCK_GROUP
    PARAMS = BlockParams
    BASE = "Icosphere.001"
    PREFIX = "STG_block"


_FOR_TREE: dict[str, type[Generator]] = {
    data_io.TREE_GROUP: TreeGenerator,
    data_io.BLOCK_GROUP: BlockGenerator,
}


# --------------------------------------------------------------------------------------
# presets
# --------------------------------------------------------------------------------------

def build_preset(which: "str | int" = 0, **kwargs) -> Generator:
    """
    Recreate one shipped object, transform and extra modifiers included.

        >>> gen = build_preset("Tree Big Fantasy")           # doctest: +SKIP
        >>> gen.object.name                                  # doctest: +SKIP
        'STG_presetTreeBigFantasy'
    """
    gen = Generator.from_preset(which, **{k: v for k, v in kwargs.items()
                                          if k not in ("collection", "rebuild")})
    gen.build(collection=kwargs.get("collection"),
              rebuild=kwargs.get("rebuild", True))
    return gen


def build_all_presets(*, spacing: float = 12.0, per_row: int = 5,
                      collection: "bpy.types.Collection | None" = None,
                      which: "Iterable[str] | None" = None) -> list[Generator]:
    """
    Lay every preset out on a grid, which is the quickest way to see the range.

    Ignores each preset's own location in favour of the grid; everything else --
    rotation, scale, parameters, the wind modifier -- is as shipped.
    """
    names = list(which) if which is not None else _presets.names()
    nodegroups.ensure_library()
    out = []
    for i, label in enumerate(names):
        gen = Generator.from_preset(label)
        gen.location = ((i % per_row) * spacing, (i // per_row) * spacing, 0.0)
        gen.build(collection=collection, rebuild=False)
        out.append(gen)
    return out
