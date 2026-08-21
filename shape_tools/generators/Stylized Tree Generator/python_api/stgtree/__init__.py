"""
Stylized Tree Generator, reverse-engineered into a Python API.

A commercial Blender asset -- a 313-node Geometry Nodes tree generator with 36
parameters, 26 node groups, 31 materials and 12 leaf textures -- extracted from
its ``.blend`` and rebuilt from baked data.  The original file is not needed at
runtime; the graphs, the materials and the artwork all ship inside the package.

    >>> import stgtree
    >>> gen = stgtree.tree(height=9.5, leaves_material="leaves03")
    >>> obj = gen.build()

or start from one of the twelve configurations the asset shipped with:

    >>> gen = stgtree.preset("Birch")
    >>> gen.set(**{"leaves.density": 30})                    # doctest: +SKIP
    >>> gen.build()                                          # doctest: +SKIP

What lives where
----------------

:mod:`stgtree.params`
    The 36 parameters as nested dataclasses, with the section names the original
    author encoded in fake panel headers -- ``trunk.width`` vs ``branches.width``.
:mod:`stgtree.presets`
    The twelve recovered configurations, plus the one shipped object whose
    parameters were destroyed by applying the modifier.
:mod:`stgtree.generator`
    Object + modifier + evaluation.  :class:`~stgtree.generator.TreeGenerator`
    and :class:`~stgtree.generator.BlockGenerator`.
:mod:`stgtree.nodegroups`
    Rebuilds the graphs into the current file from ``data/stg_ir.json.gz``.
:mod:`stgtree.quirks`
    Behaviour that looks like a mistake and is reproduced anyway, and the short
    list of things that cannot be reproduced exactly.
:mod:`stgtree.data_io`
    The baked data.  Imports no :mod:`bpy`, so the schema and presets can be read
    from plain Python.

:mod:`blendkit`, the sibling package, is the workflow-agnostic toolkit that did
the extracting; it works on any ``.blend``.
"""
from __future__ import annotations

__version__ = "1.0.0"

from . import data_io, params, presets, quirks

# bpy-dependent modules: importable only inside Blender / the bpy module.
try:
    from . import generator, nodegroups
    from .generator import (BlockGenerator, Generator, TreeGenerator,
                            build_all_presets, build_preset)
    _HAVE_BPY = True
except ImportError:                                          # pragma: no cover
    _HAVE_BPY = False

from .params import BlockParams, TreeParams, WindParams, ScatterParams
from .presets import PRESETS

__all__ = [
    "TreeParams", "BlockParams", "WindParams", "ScatterParams", "PRESETS",
    "params", "presets", "quirks", "data_io", "__version__",
]

if _HAVE_BPY:
    __all__ += ["Generator", "TreeGenerator", "BlockGenerator", "generator",
                "nodegroups", "build_preset", "build_all_presets",
                "tree", "bush", "preset"]

    def tree(**dotted) -> TreeGenerator:
        """
        A tree generator, with parameters given as keyword arguments.

            stgtree.tree(**{"trunk.height": 9.5, "leaves.density": 25})
            stgtree.tree(height=9.5)          # bare names, when unambiguous

        ``name``, ``location``, ``rotation_euler``, ``scale`` and ``base_mesh``
        are taken as object settings rather than parameters.
        """
        return _make(TreeGenerator, dotted)

    def bush(**dotted) -> BlockGenerator:
        """A canopy-block generator (the bushes), same calling convention."""
        return _make(BlockGenerator, dotted)

    def preset(which="Birch", **dotted) -> Generator:
        """
        One of the twelve recovered configurations, optionally adjusted.

            stgtree.preset("Tree Big Fantasy", **{"trunk.height": 12})
        """
        gen = Generator.from_preset(which)
        if dotted:
            gen.params = gen.params.with_(**dotted)
        return gen

    _OBJECT_KWARGS = {"name", "location", "rotation_euler", "scale", "base_mesh",
                      "modifier_name"}

    def _make(klass, dotted: dict):
        obj_kw = {k: v for k, v in dotted.items() if k in _OBJECT_KWARGS}
        p = klass.PARAMS()
        # An object setting and a parameter can share a bare name -- scale= is both
        # the object's scale and the bush's leaves_block.scale.  Silently preferring
        # one would be the wrong kind of convenient, so say so and make the caller
        # pick the dotted form.
        flat = p.flat()
        for key in obj_kw:
            clash = [k for k in flat if k == key or k.rsplit(".", 1)[-1] == key]
            if clash:
                raise TypeError(
                    f"{key!r} is both an object setting and a parameter "
                    f"({', '.join(clash)}). Use the dotted parameter name, e.g. "
                    f"**{{{clash[0]!r}: ...}}, or set the object's {key} after "
                    f"build().")
        rest = {k: v for k, v in dotted.items() if k not in _OBJECT_KWARGS}
        if rest:
            p = p.with_(**rest)
        return klass(p, **obj_kw)
