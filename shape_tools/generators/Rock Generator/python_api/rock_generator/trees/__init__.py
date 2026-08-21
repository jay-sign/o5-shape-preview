"""Generated specs for every node tree lifted out of the source .blend.

TREES     : tree name -> SPEC dict (node groups)
MATERIALS : material name -> SPEC dict
SCENES    : list of scene render-state specs

Both registries are what ``blendnodes.runtime`` walks to satisfy Group node
references recursively, so a caller only ever has to ask for the top-level
tree they actually want.
"""

from . import _compositing_nodetree as _t_compositing_nodetree
from . import _dirt as _t_dirt
from . import _distribute_rocks as _t_distribute_rocks
from . import _rock_gn as _t_rock_gn
from . import _rockydirt as _t_rockydirt
from . import _storeposition as _t_storeposition
from . import mat_material_001 as _m_material_001
from . import mat_rockgen as _m_rockgen
from ._scenes import SCENES

TREES = {
    'Compositing Nodetree': _t_compositing_nodetree.SPEC,
    'Dirt': _t_dirt.SPEC,
    'Distribute Rocks': _t_distribute_rocks.SPEC,
    'Rock_GN': _t_rock_gn.SPEC,
    'RockyDirt': _t_rockydirt.SPEC,
    'StorePosition': _t_storeposition.SPEC,
}

MATERIALS = {
    'Material.001': _m_material_001.SPEC,
    'RockGen': _m_rockgen.SPEC,
}

__all__ = ["TREES", "MATERIALS", "SCENES"]
