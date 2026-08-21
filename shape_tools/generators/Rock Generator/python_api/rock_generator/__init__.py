"""Procedural rock generator, reconstructed in Python from ``Rock_GN.blend``.

The original .blend is not required at runtime: node trees, materials, scene
render state and the sculpted terrain (with its hand-painted density weights)
all ship as generated data modules.

    from rock_generator import api, RockParams, ScatterParams
"""

from .params import RockParams, ScatterParams

__all__ = ["api", "RockParams", "ScatterParams"]
