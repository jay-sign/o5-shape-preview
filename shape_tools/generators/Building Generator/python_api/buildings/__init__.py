"""
buildings -- the Buildings Generator workflow, reimplemented in Python.

A reverse-engineered, .blend-free rewrite of the Geometry Nodes building
generator: 29 recovered presets, 28 facade panels, 29 PBR material
configurations, and two interchangeable build backends.

Quick start::

    from buildings import BuildingGenerator

    gen = BuildingGenerator.from_preset("Building 7", floors=8)
    gen.build()            # Geometry Nodes object, Floors as a modifier input
    gen.build_mesh()       # identical geometry, evaluated in Python, no modifier

Beyond the presets::

    BuildingGenerator.box(width=4, depth=3, floors=20).build()

Textures are not bundled (they are packed photographs in the original).  Pass
``texture_dir=`` to point at a folder of the original filenames; without one,
materials build with neutral procedural stand-ins so everything still renders.

Layout
------
``presets``         the 29 recovered parameter sets (wall + slab placements)
``facades``         the 28 captured panel meshes, plus :func:`facades.quad`
``material_specs``  the 29 captured shader configurations, as data
``materials``       :class:`~.materials.FacadeMaterial`, rebuilds those shaders
``generator``       :class:`~.generator.BuildingGenerator`, the Geometry Nodes path
``direct``          the same maths in bmesh, no modifier and no depsgraph

For faithful, byte-level replay of the original file (all 29 graphs node for
node), use the sibling ``blendkit`` package instead -- this one is the clean
rewrite.
"""

from __future__ import annotations

from . import direct, facades, material_specs, materials, presets
from .direct import MeshData, align_rotation, build_mesh_data, line_points
from .facades import PANELS, Panel, quad
from .generator import BuildingGenerator, build_all_presets
from .material_specs import MATERIAL_SPECS
from .materials import FacadeMaterial
from .presets import (BASE_Z, BY_NODE_GROUP, FLOOR_HEIGHT, PRESET_ORDER,
                      PRESETS, BuildingPreset, SlabPlacement, WallPlacement)

__all__ = [
    # modules
    "presets", "facades", "materials", "material_specs", "generator", "direct",
    # parameters
    "BuildingPreset", "WallPlacement", "SlabPlacement",
    "PRESETS", "PRESET_ORDER", "BY_NODE_GROUP", "FLOOR_HEIGHT", "BASE_Z",
    # geometry
    "Panel", "PANELS", "quad",
    "MeshData", "build_mesh_data", "align_rotation", "line_points",
    # materials
    "FacadeMaterial", "MATERIAL_SPECS",
    # entry points
    "BuildingGenerator", "build_all_presets", "get_preset", "build",
]

__version__ = "1.0.0"

#: Look up one of the 29 recovered presets by name, index, or node group name.
get_preset = presets.get


def build(preset="Building 1", floors: int = 3, *, mesh: bool = False,
          name: str | None = None, collection=None, realize: bool = False,
          **kwargs):
    """
    One-liner: build a preset and return the object.

    ``mesh=True`` uses the bmesh path (a plain mesh, no modifier); otherwise you
    get a Geometry Nodes object whose ``Floors`` input stays editable.
    ``realize=True`` adds a Realize Instances node so the evaluated result is
    real geometry rather than instances -- needed if you want to measure or
    export it, ignored on the ``mesh=True`` path where it is always true.

    Remaining keyword arguments configure the generator itself (``panel``,
    ``floor_height``, ``base_z``, ``texture_dir``, ``with_materials``,
    ``include_orphan_walls``).
    """
    gen = BuildingGenerator.from_preset(preset, floors=floors, **kwargs)
    if mesh:
        return gen.build_mesh(name=name, collection=collection)
    return gen.build(name=name, collection=collection, realize=realize)
