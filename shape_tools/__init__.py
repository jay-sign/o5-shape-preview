"""Shape tools: seven validated Blender generators behind one calling convention,
plus the sub-agent tools that commission assets from them.

Two audiences, and they must not collide:

* The **agent process** imports :mod:`shape_tools.agent_tools` and
  :mod:`shape_tools.registry`. Neither touches ``bpy``.
* The **Blender subprocess** imports :mod:`shape_tools.generators`,
  :mod:`shape_tools.materials` and :mod:`shape_tools.scene`, which do.

Submodules are therefore resolved lazily (PEP 562), so
``from shape_tools import shape_tools`` in an agent never drags a 200 MB Blender
runtime into the conversation process.

    # in an agent
    from shape_tools import shape_tools
    coder.tools.include(shape_tools)

    # inside Blender
    import shape_tools as st
    ground = st.make("terrain", size_x=200, size_y=200, seed=7)
    rock = st.make("rock", seed=3, size=1.4)
    st.place_on(rock, ground, 12.0, -4.0, sink=0.15)
    st.preview([ground, rock], "out")
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from .registry import KINDS, SPECS, catalogue, describe, spec

__all__ = [
    # registry (bpy-free)
    "KINDS", "SPECS", "spec", "describe", "catalogue",
    # submodules
    "registry", "runner", "scene", "generators", "materials", "surfaces",
    "lighting", "agent_tools", "design", "child", "export", "selftest", "swatches",
    # bpy-side conveniences, re-exported lazily
    "make", "instance", "measure", "measure_all", "bake", "preview", "place_on",
    "height_at", "export_blend", "save_blend", "export_glb", "reset", "ensure_collection", "material",
    "apply_material", "light", "stand_in", "summary", "world_bounds",
    # agent-side
    "shape_tools", "bind",
]

_SUBMODULES = {
    "registry", "runner", "scene", "generators", "materials", "surfaces",
    "lighting", "agent_tools", "design", "child", "export", "selftest", "swatches",
}

# attribute -> submodule that defines it
_FORWARD = {
    "make": "generators",
    "instance": "generators",
    "measure": "scene",
    "measure_all": "scene",
    "summary": "scene",
    "world_bounds": "scene",
    "bake": "scene",
    "preview": "scene",
    "place_on": "scene",
    "light": "scene",
    "stand_in": "scene",
    "height_at": "scene",
    "export_blend": "scene",
    "save_blend": "scene",
    "export_glb": "scene",
    "reset": "scene",
    "ensure_collection": "scene",
    "material": "materials",
    "apply_material": "materials",
    "shape_tools": "agent_tools",
    "bind": "agent_tools",
    "run_bpy": "runner",
}


def __getattr__(name: str):
    import importlib

    if name in _SUBMODULES:
        return importlib.import_module(f".{name}", __name__)
    if name in _FORWARD:
        module = importlib.import_module(f".{_FORWARD[name]}", __name__)
        return getattr(module, name)
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


def __dir__() -> list[str]:
    return sorted(set(__all__) | set(globals()))


if TYPE_CHECKING:  # give editors the real names without importing bpy at runtime
    from .generators import instance, make
    from .materials import apply_material, material
    from .runner import run_bpy
    from .scene import (
        bake, ensure_collection, export_blend, export_glb, height_at, light, measure, measure_all,
        place_on, preview, reset, save_blend, stand_in, summary, world_bounds,
    )
