"""Generated mesh data for authored input geometry.

MESHES : object name -> SPEC dict, consumed by
         ``blendnodes.meshdata.build_mesh``.
"""

from . import _cam_focus_001 as _cam_focus_001_m
from . import _plane as _plane_m
from . import _rock_gn as _rock_gn_m

MESHES = {
    'Cam_Focus.001': _cam_focus_001_m.SPEC,
    'Plane': _plane_m.SPEC,
    'Rock_GN': _rock_gn_m.SPEC,
}

__all__ = ["MESHES"]
