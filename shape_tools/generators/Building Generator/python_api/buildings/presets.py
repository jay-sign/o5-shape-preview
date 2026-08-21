"""
The 29 building presets, distilled from the source file's node graphs.

Each preset is the *semantic* content of one ``bN`` Geometry Nodes group: where
its wall panels sit on a 1x1 grid, how they are turned, and the roof/floor slab
block.  Everything the original graph hard-codes as node values lives here as
plain data, so a preset can be read, edited, or replaced wholesale.

Notes preserved from the original:

* ``walls`` holds only the placements that actually reach Join Geometry.
  ``orphan_walls`` holds authored-but-disconnected branches -- 17 of the 29
  groups have two.  They are kept because dropping them silently would change
  the vertex count if someone reconnects them, and because they record what the
  author intended.
* ``base_z`` (4.9) cancels the offset baked into the captured panel geometry.
  With a clean panel from ``facades.quad()`` you want ``base_z=0``.
* ``slab.points`` is ``None`` when the slab repeats once per floor, or an int
  when the original pinned it to a fixed count (16 of the 29 groups pin it).
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field

#: Vertical spacing between storeys, from the Mesh Line offset.
FLOOR_HEIGHT = 1.0

#: Z offset applied to every wall branch by its Transform node.
BASE_Z = 4.9


@dataclass(frozen=True)
class WallPlacement:
    """One column of stacked facade panels."""

    x: float
    y: float
    rotation_z: float = 0.0          # radians, about +Z
    z: float = BASE_Z
    order: int = 0                   # position in the original Join Geometry

    @property
    def rotation_z_deg(self) -> float:
        return math.degrees(self.rotation_z)

    @property
    def translation(self) -> tuple[float, float, float]:
        return (self.x, self.y, self.z)


@dataclass(frozen=True)
class SlabPlacement:
    """The box that forms each floor plate / roof cap."""

    size: tuple[float, float, float]
    translation: tuple[float, float, float]
    scale: tuple[float, float, float] = (1.0, 1.0, 1.0)
    points: int | None = None        # None -> one per floor
    material: str | None = None
    order: int = 0

    @property
    def effective_size(self) -> tuple[float, float, float]:
        """Cube size after the pre-instance Transform scale."""
        return tuple(s * k for s, k in zip(self.size, self.scale))


@dataclass(frozen=True)
class BuildingPreset:
    """A complete building recipe: panels, slab, and provenance."""

    name: str                        # 'Building 1' -- as the original addon shows it
    node_group: str                  # 'b1'          -- source node group
    panel: str                       # 'f1'          -- captured facade panel
    collection: str                  # 'fc1'         -- collection the graph reads
    walls: tuple[WallPlacement, ...] = ()
    orphan_walls: tuple[WallPlacement, ...] = ()
    slab: SlabPlacement | None = None

    @property
    def index(self) -> int:
        return int(self.name.split()[-1])

    def footprint(self) -> tuple[tuple[float, float], tuple[float, float]]:
        """(x range, y range) covered by the connected wall placements."""
        if not self.walls:
            return ((0.0, 0.0), (0.0, 0.0))
        xs = [w.x for w in self.walls]
        ys = [w.y for w in self.walls]
        return ((min(xs), max(xs)), (min(ys), max(ys)))

    def counts(self, floors: int, panel_verts: int, panel_faces: int):
        """Predicted (verts, faces) of the realized mesh -- validated to match."""
        slab_n = floors if (self.slab is None or self.slab.points is None) \
            else self.slab.points
        v = panel_verts * floors * len(self.walls) + 8 * slab_n
        f = panel_faces * floors * len(self.walls) + 6 * slab_n
        return v, f


PRESETS: dict[str, BuildingPreset] = {}

PRESETS["Building 1"] = BuildingPreset(
    name="Building 1",
    node_group="b1",
    panel="f1",
    collection="fc1",
    walls=(
        WallPlacement(-1.0, 0.9999999, 0.0, 4.8999996, 0),
        WallPlacement(-1.0, 0.0, 0.0, 4.8999996, 1),
        WallPlacement(0.0, 0.0, 0.0, 4.8999996, 2),
        WallPlacement(0.0, 0.9999999, 0.0, 4.8999996, 4),
        WallPlacement(-0.5, 1.4999999, 1.5707964, 4.9000001, 5),
        WallPlacement(-0.5, -0.5, 4.712389, 4.9000001, 6),
    ),
    slab=SlabPlacement(
        size=(1.1, 2.0999999, 0.1),
        translation=(-0.5, 0.5, 1.05),
        scale=(1.0, 1.0, 1.0),
        points=None,
        material='window1',
        order=3,
    ),
)
PRESETS["Building 2"] = BuildingPreset(
    name="Building 2",
    node_group="b2",
    panel="f4",
    collection="fc4",
    walls=(
        WallPlacement(-1.0, 0.9999999, 0.0, 4.8999996, 0),
        WallPlacement(-1.0, 0.0, 0.0, 4.8999996, 1),
        WallPlacement(0.0, 0.0, 0.0, 4.8999996, 2),
        WallPlacement(0.0, 0.9999999, 0.0, 4.8999996, 4),
        WallPlacement(-0.5, 1.4999999, 1.5707964, 4.9000001, 5),
        WallPlacement(-0.5, -0.5, 4.712389, 4.9000001, 6),
    ),
    slab=SlabPlacement(
        size=(1.1, 2.0999999, 0.1),
        translation=(-0.5, 0.5, 1.3),
        scale=(0.97, 0.97, 0.2),
        points=None,
        material='w4',
        order=3,
    ),
)
PRESETS["Building 3"] = BuildingPreset(
    name="Building 3",
    node_group="b3",
    panel="f2",
    collection="fc2",
    walls=(
        WallPlacement(-1.0, 0.9999999, 0.0, 4.8999996, 0),
        WallPlacement(0.0, 0.9999999, 0.0, 4.8999996, 2),
        WallPlacement(-0.5, 1.4999999, 1.5707964, 4.9000001, 3),
        WallPlacement(-0.5, 0.501, 4.712389, 4.9000001, 4),
    ),
    orphan_walls=(
        WallPlacement(0.0, 0.0, 0.0, 4.8999996, 5),
        WallPlacement(-1.0, 0.0, 0.0, 4.8999996, 5),
    ),
    slab=SlabPlacement(
        size=(1.1, 2.0999999, 0.1),
        translation=(-0.5, 1.0, 1.3),
        scale=(0.94, 0.48, 0.2),
        points=None,
        material='w2',
        order=1,
    ),
)
PRESETS["Building 4"] = BuildingPreset(
    name="Building 4",
    node_group="b4",
    panel="f3",
    collection="fc3",
    walls=(
        WallPlacement(-1.0, 0.9999999, 0.0, 4.8999996, 0),
        WallPlacement(0.0, 0.9999999, 0.0, 4.8999996, 2),
        WallPlacement(-0.5, 1.4999999, 1.5707964, 4.9000001, 3),
        WallPlacement(-0.5, 0.501, 4.712389, 4.9000001, 4),
    ),
    orphan_walls=(
        WallPlacement(0.0, 0.0, 0.0, 4.8999996, 5),
        WallPlacement(-1.0, 0.0, 0.0, 4.8999996, 5),
    ),
    slab=SlabPlacement(
        size=(1.1, 2.0999999, 0.1),
        translation=(-0.5, 1.0, 3.3),
        scale=(0.94, 0.48, 0.2),
        points=1,
        material='w3',
        order=1,
    ),
)
PRESETS["Building 5"] = BuildingPreset(
    name="Building 5",
    node_group="b5",
    panel="f4",
    collection="fc4",
    walls=(
        WallPlacement(-1.0, 0.9999999, 0.0, 4.8999996, 0),
        WallPlacement(0.0, 0.9999999, 0.0, 4.8999996, 2),
        WallPlacement(-0.5, 1.4999999, 1.5707964, 4.9000001, 3),
        WallPlacement(-0.5, 0.501, 4.712389, 4.9000001, 4),
    ),
    orphan_walls=(
        WallPlacement(0.0, 0.0, 0.0, 4.8999996, 5),
        WallPlacement(-1.0, 0.0, 0.0, 4.8999996, 5),
    ),
    slab=SlabPlacement(
        size=(1.1, 2.0999999, 0.1),
        translation=(-0.5, 1.0, 3.3),
        scale=(0.94, 0.48, 0.2),
        points=1,
        material='w3',
        order=1,
    ),
)
PRESETS["Building 6"] = BuildingPreset(
    name="Building 6",
    node_group="b6",
    panel="f5",
    collection="fc5",
    walls=(
        WallPlacement(-1.0, 0.9999999, 0.0, 4.8999996, 0),
        WallPlacement(-1.0, 0.0, 0.0, 4.8999996, 1),
        WallPlacement(0.0, 0.0, 0.0, 4.8999996, 2),
        WallPlacement(0.0, 0.9999999, 0.0, 4.8999996, 4),
        WallPlacement(-0.5, 1.4999999, 1.5707964, 4.9000001, 5),
        WallPlacement(-0.5, -0.5, 4.712389, 4.9000001, 6),
    ),
    slab=SlabPlacement(
        size=(1.1, 2.0999999, 0.1),
        translation=(-0.5, 0.5, 1.3),
        scale=(0.97, 0.97, 0.2),
        points=None,
        material='w5',
        order=3,
    ),
)
PRESETS["Building 7"] = BuildingPreset(
    name="Building 7",
    node_group="b7",
    panel="f6",
    collection="fc6",
    walls=(
        WallPlacement(-1.0, 0.9999999, 0.0, 4.8999996, 0),
        WallPlacement(-1.0, 0.0, 0.0, 4.8999996, 1),
        WallPlacement(0.0, 0.0, 0.0, 4.8999996, 2),
        WallPlacement(0.0, 0.9999999, 0.0, 4.8999996, 4),
        WallPlacement(-0.5, 1.4999999, 1.5707964, 4.9000001, 5),
        WallPlacement(-0.5, -0.5, 4.712389, 4.9000001, 6),
    ),
    slab=SlabPlacement(
        size=(1.1, 2.0999999, 0.1),
        translation=(-0.5, 0.5, 1.3),
        scale=(0.97, 0.97, 0.2),
        points=None,
        material='w6',
        order=3,
    ),
)
PRESETS["Building 8"] = BuildingPreset(
    name="Building 8",
    node_group="b8",
    panel="f7",
    collection="fc7",
    walls=(
        WallPlacement(-1.0, 0.9999999, 0.0, 4.8999996, 0),
        WallPlacement(0.0, 0.9999999, 0.0, 4.8999996, 2),
        WallPlacement(-0.5, 1.4999999, 1.5707964, 4.9000001, 3),
        WallPlacement(-0.5, 0.501, 4.712389, 4.9000001, 4),
    ),
    orphan_walls=(
        WallPlacement(0.0, 0.0, 0.0, 4.8999996, 5),
        WallPlacement(-1.0, 0.0, 0.0, 4.8999996, 5),
    ),
    slab=SlabPlacement(
        size=(1.1, 2.0999999, 0.1),
        translation=(-0.5, 1.0, 3.3),
        scale=(0.94, 0.48, 0.2),
        points=1,
        material='w3',
        order=1,
    ),
)
PRESETS["Building 9"] = BuildingPreset(
    name="Building 9",
    node_group="b9",
    panel="f8",
    collection="fc8",
    walls=(
        WallPlacement(-1.0, 0.9999999, 0.0, 4.8999996, 0),
        WallPlacement(0.0, 0.9999999, 0.0, 4.8999996, 2),
        WallPlacement(-0.5, 1.4999999, 1.5707964, 4.9000001, 3),
        WallPlacement(-0.5, 0.501, 4.712389, 4.9000001, 4),
    ),
    orphan_walls=(
        WallPlacement(0.0, 0.0, 0.0, 4.8999996, 5),
        WallPlacement(-1.0, 0.0, 0.0, 4.8999996, 5),
    ),
    slab=SlabPlacement(
        size=(1.1, 2.0999999, 0.1),
        translation=(-0.5, 1.0, 3.3),
        scale=(0.94, 0.48, 0.2),
        points=1,
        material='w3',
        order=1,
    ),
)
PRESETS["Building 10"] = BuildingPreset(
    name="Building 10",
    node_group="b10",
    panel="f9",
    collection="fc9",
    walls=(
        WallPlacement(-1.0, 0.9999999, 0.0, 4.8999996, 0),
        WallPlacement(0.0, 0.9999999, 0.0, 4.8999996, 2),
        WallPlacement(-0.5, 1.4999999, 1.5707964, 4.9000001, 3),
        WallPlacement(-0.5, 0.501, 4.712389, 4.9000001, 4),
    ),
    orphan_walls=(
        WallPlacement(0.0, 0.0, 0.0, 4.8999996, 5),
        WallPlacement(-1.0, 0.0, 0.0, 4.8999996, 5),
    ),
    slab=SlabPlacement(
        size=(1.1, 2.0999999, 0.1),
        translation=(-0.5, 1.0, 3.3),
        scale=(0.94, 0.48, 0.2),
        points=1,
        material='w3',
        order=1,
    ),
)
PRESETS["Building 11"] = BuildingPreset(
    name="Building 11",
    node_group="b11",
    panel="f10",
    collection="fc10",
    walls=(
        WallPlacement(-1.0, 0.9999999, 0.0, 4.8999996, 0),
        WallPlacement(-1.0, 0.0, 0.0, 4.8999996, 1),
        WallPlacement(0.0, 0.0, 0.0, 4.8999996, 2),
        WallPlacement(0.0, 0.9999999, 0.0, 4.8999996, 4),
        WallPlacement(-0.5, 1.4999999, 1.5707964, 4.9000001, 5),
        WallPlacement(-0.5, -0.5, 4.712389, 4.9000001, 6),
    ),
    slab=SlabPlacement(
        size=(1.1, 2.0999999, 0.1),
        translation=(-0.5, 0.5, 1.3),
        scale=(0.97, 0.97, 0.2),
        points=None,
        material='w6',
        order=3,
    ),
)
PRESETS["Building 12"] = BuildingPreset(
    name="Building 12",
    node_group="b12",
    panel="f11",
    collection="fc11",
    walls=(
        WallPlacement(-1.0, 0.9999999, 0.0, 4.8999996, 0),
        WallPlacement(0.0, 0.9999999, 0.0, 4.8999996, 2),
        WallPlacement(-0.5, 1.4999999, 1.5707964, 4.9000001, 3),
        WallPlacement(-0.5, 0.503, 4.712389, 4.9000001, 4),
    ),
    orphan_walls=(
        WallPlacement(0.0, 0.0, 0.0, 4.8999996, 5),
        WallPlacement(-1.0, 0.0, 0.0, 4.8999996, 5),
    ),
    slab=SlabPlacement(
        size=(1.1, 2.0999999, 0.1),
        translation=(-0.5, 1.0, 3.3),
        scale=(0.94, 0.48, 0.2),
        points=1,
        material='w3',
        order=1,
    ),
)
PRESETS["Building 13"] = BuildingPreset(
    name="Building 13",
    node_group="b13",
    panel="f12",
    collection="fc12",
    walls=(
        WallPlacement(-1.0, 0.9999999, 0.0, 4.8999996, 0),
        WallPlacement(-1.0, 0.0, 0.0, 4.8999996, 1),
        WallPlacement(0.0, 0.0, 0.0, 4.8999996, 2),
        WallPlacement(0.0, 0.9999999, 0.0, 4.8999996, 4),
        WallPlacement(-0.5, 1.4999999, 1.5707964, 4.9000001, 5),
        WallPlacement(-0.5, -0.5, 4.712389, 4.9000001, 6),
    ),
    slab=SlabPlacement(
        size=(1.1, 2.0999999, 0.1),
        translation=(-0.5, 0.5, 1.3),
        scale=(0.97, 0.97, 0.2),
        points=None,
        material='w6',
        order=3,
    ),
)
PRESETS["Building 14"] = BuildingPreset(
    name="Building 14",
    node_group="b14",
    panel="f13",
    collection="fc13",
    walls=(
        WallPlacement(-1.0, 0.9999999, 0.0, 4.8999996, 0),
        WallPlacement(-1.0, 0.0, 0.0, 4.8999996, 1),
        WallPlacement(0.0, 0.0, 0.0, 4.8999996, 2),
        WallPlacement(0.0, 0.9999999, 0.0, 4.8999996, 4),
        WallPlacement(-0.5, 1.4999999, 1.5707964, 4.9000001, 5),
        WallPlacement(-0.5, -0.5, 4.712389, 4.9000001, 6),
    ),
    slab=SlabPlacement(
        size=(1.1, 2.0999999, 0.1),
        translation=(-0.5, 0.5, 1.3),
        scale=(0.97, 0.97, 0.2),
        points=None,
        material='w6',
        order=3,
    ),
)
PRESETS["Building 15"] = BuildingPreset(
    name="Building 15",
    node_group="b15",
    panel="f13",
    collection="fc13",
    walls=(
        WallPlacement(-1.0, 0.9999999, 0.0, 4.8999996, 0),
        WallPlacement(0.0, 0.9999999, 0.0, 4.8999996, 2),
        WallPlacement(-0.5, 1.4999999, 1.5707964, 4.9000001, 3),
        WallPlacement(-0.5, 0.501, 4.712389, 4.9000001, 4),
    ),
    orphan_walls=(
        WallPlacement(0.0, 0.0, 0.0, 4.8999996, 5),
        WallPlacement(-1.0, 0.0, 0.0, 4.8999996, 5),
    ),
    slab=SlabPlacement(
        size=(1.1, 2.0999999, 0.1),
        translation=(-0.5, 1.0, 3.3),
        scale=(0.94, 0.48, 0.2),
        points=1,
        material='w3',
        order=1,
    ),
)
PRESETS["Building 16"] = BuildingPreset(
    name="Building 16",
    node_group="b16",
    panel="f14",
    collection="fc14",
    walls=(
        WallPlacement(-1.0, 0.9999999, 0.0, 4.8999996, 0),
        WallPlacement(-1.0, 0.0, 0.0, 4.8999996, 1),
        WallPlacement(0.0, 0.0, 0.0, 4.8999996, 2),
        WallPlacement(0.0, 0.9999999, 0.0, 4.8999996, 4),
        WallPlacement(-0.5, 1.4999999, 1.5707964, 4.9000001, 5),
        WallPlacement(-0.5, -0.5, 4.712389, 4.9000001, 6),
    ),
    slab=SlabPlacement(
        size=(1.1, 2.0999999, 0.1),
        translation=(-0.5, 0.5, 1.3),
        scale=(0.97, 0.97, 0.2),
        points=None,
        material='w6',
        order=3,
    ),
)
PRESETS["Building 17"] = BuildingPreset(
    name="Building 17",
    node_group="b17",
    panel="f15",
    collection="fc15",
    walls=(
        WallPlacement(-1.0, 0.9999999, 0.0, 4.8999996, 0),
        WallPlacement(0.0, 0.9999999, 0.0, 4.8999996, 2),
        WallPlacement(-0.5, 1.4999999, 1.5707964, 4.9000001, 3),
        WallPlacement(-0.5, 0.501, 4.712389, 4.9000001, 4),
    ),
    orphan_walls=(
        WallPlacement(0.0, 0.0, 0.0, 4.8999996, 5),
        WallPlacement(-1.0, 0.0, 0.0, 4.8999996, 5),
    ),
    slab=SlabPlacement(
        size=(1.1, 2.0999999, 0.1),
        translation=(-0.5, 1.0, 3.3),
        scale=(0.94, 0.48, 0.2),
        points=1,
        material='w3',
        order=1,
    ),
)
PRESETS["Building 18"] = BuildingPreset(
    name="Building 18",
    node_group="b18",
    panel="f16",
    collection="fc16",
    walls=(
        WallPlacement(-1.0, 0.9999999, 0.0, 4.8999996, 0),
        WallPlacement(0.0, 0.9999999, 0.0, 4.8999996, 2),
        WallPlacement(-0.5, 1.4999999, 1.5707964, 4.9000001, 3),
        WallPlacement(-0.5, 0.501, 4.712389, 4.9000001, 4),
    ),
    orphan_walls=(
        WallPlacement(0.0, 0.0, 0.0, 4.8999996, 5),
        WallPlacement(-1.0, 0.0, 0.0, 4.8999996, 5),
    ),
    slab=SlabPlacement(
        size=(1.1, 2.0999999, 0.1),
        translation=(-0.5, 1.0, 3.3),
        scale=(0.94, 0.48, 0.2),
        points=1,
        material='w3',
        order=1,
    ),
)
PRESETS["Building 19"] = BuildingPreset(
    name="Building 19",
    node_group="b19",
    panel="f17",
    collection="fc17",
    walls=(
        WallPlacement(-1.0, 0.9999999, 0.0, 4.8999996, 0),
        WallPlacement(-1.0, 0.0, 0.0, 4.8999996, 1),
        WallPlacement(0.0, 0.0, 0.0, 4.8999996, 2),
        WallPlacement(0.0, 0.9999999, 0.0, 4.8999996, 4),
        WallPlacement(-0.5, 1.4999999, 1.5707964, 4.9000001, 5),
        WallPlacement(-0.5, -0.5, 4.712389, 4.9000001, 6),
    ),
    slab=SlabPlacement(
        size=(1.1, 2.0999999, 0.1),
        translation=(-0.5, 0.5, 1.3),
        scale=(0.97, 0.97, 0.2),
        points=None,
        material='w6',
        order=3,
    ),
)
PRESETS["Building 20"] = BuildingPreset(
    name="Building 20",
    node_group="b20",
    panel="f18",
    collection="fc18",
    walls=(
        WallPlacement(-1.0, 0.9999999, 0.0, 4.8999996, 0),
        WallPlacement(-1.0, 0.0, 0.0, 4.8999996, 1),
        WallPlacement(0.0, 0.0, 0.0, 4.8999996, 2),
        WallPlacement(0.0, 0.9999999, 0.0, 4.8999996, 4),
        WallPlacement(-0.5, 1.4999999, 1.5707964, 4.9000001, 5),
        WallPlacement(-0.5, -0.5, 4.712389, 4.9000001, 6),
    ),
    slab=SlabPlacement(
        size=(1.1, 2.0999999, 0.1),
        translation=(-0.5, 0.5, 1.3),
        scale=(0.97, 0.97, 0.2),
        points=None,
        material='w6',
        order=3,
    ),
)
PRESETS["Building 21"] = BuildingPreset(
    name="Building 21",
    node_group="b21",
    panel="f19",
    collection="fc19",
    walls=(
        WallPlacement(-1.0, 0.9999999, 0.0, 4.8999996, 0),
        WallPlacement(0.0, 0.9999999, 0.0, 4.8999996, 2),
        WallPlacement(-0.5, 1.4999999, 1.5707964, 4.9000001, 3),
        WallPlacement(-0.5, 0.501, 4.712389, 4.9000001, 4),
    ),
    orphan_walls=(
        WallPlacement(0.0, 0.0, 0.0, 4.8999996, 5),
        WallPlacement(-1.0, 0.0, 0.0, 4.8999996, 5),
    ),
    slab=SlabPlacement(
        size=(1.1, 2.0999999, 0.1),
        translation=(-0.5, 1.0, 3.3),
        scale=(0.94, 0.48, 0.2),
        points=1,
        material='w3',
        order=1,
    ),
)
PRESETS["Building 22"] = BuildingPreset(
    name="Building 22",
    node_group="b22",
    panel="f20",
    collection="fc20",
    walls=(
        WallPlacement(-1.0, 0.9999999, 0.0, 4.8999996, 0),
        WallPlacement(-1.0, 0.0, 0.0, 4.8999996, 1),
        WallPlacement(0.0, 0.0, 0.0, 4.8999996, 2),
        WallPlacement(0.0, 0.9999999, 0.0, 4.8999996, 4),
        WallPlacement(-0.5, 1.4999999, 1.5707964, 4.9000001, 5),
        WallPlacement(-0.5, -0.495, 4.712389, 4.9000001, 6),
    ),
    slab=SlabPlacement(
        size=(1.1, 2.0999999, 0.1),
        translation=(-0.5, 0.5, 1.3),
        scale=(0.97, 0.97, 0.2),
        points=None,
        material='w6',
        order=3,
    ),
)
PRESETS["Building 23"] = BuildingPreset(
    name="Building 23",
    node_group="b23",
    panel="f21",
    collection="fc21",
    walls=(
        WallPlacement(-1.0, 0.9999999, 0.0, 4.8999996, 0),
        WallPlacement(0.0, 0.9999999, 0.0, 4.8999996, 2),
        WallPlacement(-0.5, 1.4999999, 1.5707964, 4.9000001, 3),
        WallPlacement(-0.5, 0.503, 4.712389, 4.9000001, 4),
    ),
    orphan_walls=(
        WallPlacement(0.0, 0.0, 0.0, 4.8999996, 5),
        WallPlacement(-1.0, 0.0, 0.0, 4.8999996, 5),
    ),
    slab=SlabPlacement(
        size=(1.1, 2.0999999, 0.1),
        translation=(-0.5, 1.0, 3.3),
        scale=(0.94, 0.48, 0.2),
        points=1,
        material='w21',
        order=1,
    ),
)
PRESETS["Building 24"] = BuildingPreset(
    name="Building 24",
    node_group="b25",
    panel="f23",
    collection="fc23",
    walls=(
        WallPlacement(-1.0, 0.9999999, 0.0, 4.8999996, 0),
        WallPlacement(-1.0, 0.0, 0.0, 4.8999996, 1),
        WallPlacement(0.0, 0.0, 0.0, 4.8999996, 2),
        WallPlacement(0.0, 0.9999999, 0.0, 4.8999996, 4),
        WallPlacement(-0.5, 1.4999999, 1.5707964, 4.9000001, 5),
        WallPlacement(-0.5, -0.495, 4.712389, 4.9000001, 6),
    ),
    slab=SlabPlacement(
        size=(1.1, 2.0999999, 0.1),
        translation=(-0.5, 0.5, 1.3),
        scale=(0.97, 0.97, 0.2),
        points=None,
        material='w6',
        order=3,
    ),
)
PRESETS["Building 25"] = BuildingPreset(
    name="Building 25",
    node_group="b26",
    panel="f24",
    collection="fc24",
    walls=(
        WallPlacement(-1.0, 0.9999999, 0.0, 4.8999996, 0),
        WallPlacement(0.0, 0.9999999, 0.0, 4.8999996, 2),
        WallPlacement(-0.5, 1.4999999, 1.5707964, 4.9000001, 3),
        WallPlacement(-0.5, 0.503, 4.712389, 4.9000001, 4),
    ),
    orphan_walls=(
        WallPlacement(0.0, 0.0, 0.0, 4.8999996, 5),
        WallPlacement(-1.0, 0.0, 0.0, 4.8999996, 5),
    ),
    slab=SlabPlacement(
        size=(1.1, 2.0999999, 0.1),
        translation=(-0.5, 1.0, 3.3),
        scale=(0.94, 0.48, 0.2),
        points=1,
        material='w21',
        order=1,
    ),
)
PRESETS["Building 26"] = BuildingPreset(
    name="Building 26",
    node_group="b27",
    panel="f25",
    collection="fc25",
    walls=(
        WallPlacement(-1.0, 0.9999999, 0.0, 4.8999996, 0),
        WallPlacement(0.0, 0.9999999, 0.0, 4.8999996, 2),
        WallPlacement(-0.5, 1.4999999, 1.5707964, 4.9000001, 3),
        WallPlacement(-0.5, 0.503, 4.712389, 4.9000001, 4),
    ),
    orphan_walls=(
        WallPlacement(0.0, 0.0, 0.0, 4.8999996, 5),
        WallPlacement(-1.0, 0.0, 0.0, 4.8999996, 5),
    ),
    slab=SlabPlacement(
        size=(1.1, 2.0999999, 0.1),
        translation=(-0.5, 1.0, 3.3),
        scale=(0.94, 0.48, 0.2),
        points=1,
        material='w21',
        order=1,
    ),
)
PRESETS["Building 27"] = BuildingPreset(
    name="Building 27",
    node_group="b28",
    panel="f26",
    collection="fc26",
    walls=(
        WallPlacement(-1.0, 0.9999999, 0.0, 4.8999996, 0),
        WallPlacement(0.0, 0.9999999, 0.0, 4.8999996, 2),
        WallPlacement(-0.5, 1.4999999, 1.5707964, 4.9000001, 3),
        WallPlacement(-0.5, 0.503, 4.712389, 4.9000001, 4),
    ),
    orphan_walls=(
        WallPlacement(0.0, 0.0, 0.0, 4.8999996, 5),
        WallPlacement(-1.0, 0.0, 0.0, 4.8999996, 5),
    ),
    slab=SlabPlacement(
        size=(1.1, 2.0999999, 0.1),
        translation=(-0.5, 1.0, 3.3),
        scale=(0.94, 0.48, 0.2),
        points=1,
        material='w21',
        order=1,
    ),
)
PRESETS["Building 28"] = BuildingPreset(
    name="Building 28",
    node_group="b29",
    panel="f27",
    collection="fc27",
    walls=(
        WallPlacement(-1.0, 0.9999999, 0.0, 4.8999996, 0),
        WallPlacement(0.0, 0.9999999, 0.0, 4.8999996, 2),
        WallPlacement(-0.5, 1.4999999, 1.5707964, 4.9000001, 3),
        WallPlacement(-0.5, 0.503, 4.712389, 4.9000001, 4),
    ),
    orphan_walls=(
        WallPlacement(0.0, 0.0, 0.0, 4.8999996, 5),
        WallPlacement(-1.0, 0.0, 0.0, 4.8999996, 5),
    ),
    slab=SlabPlacement(
        size=(1.1, 2.0999999, 0.1),
        translation=(-0.5, 1.0, 3.3),
        scale=(0.94, 0.48, 0.2),
        points=1,
        material='w21',
        order=1,
    ),
)
PRESETS["Building 29"] = BuildingPreset(
    name="Building 29",
    node_group="b30",
    panel="f28",
    collection="fc28",
    walls=(
        WallPlacement(-1.0, 0.9999999, 0.0, 4.8999996, 0),
        WallPlacement(0.0, 0.9999999, 0.0, 4.8999996, 2),
        WallPlacement(-0.5, 1.4999999, 1.5707964, 4.9000001, 3),
        WallPlacement(-0.5, 0.503, 4.712389, 4.9000001, 4),
    ),
    orphan_walls=(
        WallPlacement(0.0, 0.0, 0.0, 4.8999996, 5),
        WallPlacement(-1.0, 0.0, 0.0, 4.8999996, 5),
    ),
    slab=SlabPlacement(
        size=(1.1, 2.0999999, 0.1),
        translation=(-0.5, 1.0, 3.3),
        scale=(0.94, 0.48, 0.2),
        points=1,
        material='w21',
        order=1,
    ),
)


#: Presets in the order the original addon's dropdown lists them.
PRESET_ORDER = tuple(sorted(PRESETS, key=lambda n: PRESETS[n].index))

#: node group name -> preset, for cross-referencing the source file.
BY_NODE_GROUP = {p.node_group: p for p in PRESETS.values()}


def get(name_or_index) -> BuildingPreset:
    """
    Look up a preset by display name ('Building 7'), bare index (7), or node
    group name ('b7').
    """
    if isinstance(name_or_index, BuildingPreset):
        return name_or_index
    if isinstance(name_or_index, int):
        key = f'Building {name_or_index}'
        if key not in PRESETS:
            raise KeyError(f'no preset #{name_or_index}; 1..{len(PRESETS)} minus gaps')
        return PRESETS[key]
    if name_or_index in PRESETS:
        return PRESETS[name_or_index]
    if name_or_index in BY_NODE_GROUP:
        return BY_NODE_GROUP[name_or_index]
    raise KeyError(f'unknown preset {name_or_index!r}; try one of {list(PRESET_ORDER)}')
