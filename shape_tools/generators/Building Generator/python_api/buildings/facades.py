"""
Facade panel geometry captured from the source file.

Each panel is one storey of one wall face.  The vertex coordinates are in the
panel's own local space; ``origin_offset`` is the source object's world
translation, which the original graph bakes in via Collection Info with
``transform_space='ORIGINAL'``.  ``world_verts()`` gives you the coordinates the
Geometry Nodes graph actually instances.

Panels are authored **lying flat in the XY plane**: local +X is the storey
direction and local Y is the panel width.  The graph's *Align Euler to Vector*
node stands them up by rotating +X onto +Z -- a -90 degree turn about +Y that
maps ``(x, y, z) -> (-z, y, x)`` -- so the panel's X extent becomes its height
and its Z extent becomes its (usually zero) thickness.

The captured panels sit about 4.1 units along their storey axis once the origin
offset is folded in, which is exactly what the graph's ``+4.9`` Z offset
cancels.  :meth:`Panel.normalized` undoes that pairing if you would rather work
from the origin with ``base_z=0``.

Nearly every panel is a single quad; ``f1`` is a 10-vertex recessed frame.
"""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class Panel:
    """One facade panel: local geometry plus the offset baked into it."""

    name: str
    verts: tuple[tuple[float, float, float], ...]
    faces: tuple[tuple[int, ...], ...]
    uvs: tuple[tuple[float, float], ...] = ()
    material: str | None = None
    origin_offset: tuple[float, float, float] = (0.0, 0.0, 0.0)

    def world_verts(self) -> list[tuple[float, float, float]]:
        """Local verts shifted by origin_offset, i.e. what the graph sees."""
        ox, oy, oz = self.origin_offset
        return [(x + ox, y + oy, z + oz) for x, y, z in self.verts]

    def bounds(self, world: bool = True):
        """Axis-aligned bounds as ((minx, maxx), (miny, maxy), (minz, maxz))."""
        vs = self.world_verts() if world else list(self.verts)
        return tuple((min(v[i] for v in vs), max(v[i] for v in vs))
                     for i in range(3))

    @property
    def storey_height(self) -> float:
        """Panel extent along its own long axis -- one storey in the output."""
        (x0, x1), _, _ = self.bounds(world=False)
        return x1 - x0

    @property
    def width(self) -> float:
        """Panel extent across the wall -- how much footprint one bay covers."""
        _, (y0, y1), _ = self.bounds(world=False)
        return y1 - y0

    def normalized(self, name: str | None = None) -> "Panel":
        """
        The same panel with its baked-in offset folded in and re-zeroed.

        The captured panels carry their source object's world translation, which
        puts them ~4.1 units up their storey axis and off-centre across it; the
        ``+4.9`` the original graph adds is what cancels that.  This returns an
        equivalent panel at the origin -- storey axis starting at ``x=0``, width
        centred on ``y=0`` -- so it builds correctly with ``base_z=0``.

        Z is left alone: it is the wall-normal direction after alignment, and
        keeping it puts the panel's front face on the placement plane.
        """
        vs = self.world_verts()
        x0 = min(v[0] for v in vs)
        ys = [v[1] for v in vs]
        cy = (min(ys) + max(ys)) / 2.0
        return Panel(
            name=name or f"{self.name}_norm",
            verts=tuple((x - x0, y - cy, z) for x, y, z in vs),
            faces=self.faces,
            uvs=self.uvs,
            material=self.material,
        )


PANELS: dict[str, Panel] = {}

PANELS["f1"] = Panel(
    name="f1",
    verts=((0.501154, -0.501154, 0.0), (0.501154, 0.501154, 0.0), (-0.501154, -0.501154, 0.0), (-0.501154, 0.501154, 0.0), (-0.43646, -0.501154, 0.0), (-0.43646, 0.501154, 0.0), (-0.43646, 0.501154, -0.01213), (-0.501154, 0.501154, -0.01213), (-0.501154, -0.501154, -0.01213), (-0.43646, -0.501154, -0.01213),),
    faces=((3, 2, 8, 7), (0, 1, 5, 4), (9, 6, 7, 8), (4, 5, 6, 9), (2, 4, 9, 8), (5, 3, 7, 6),),
    uvs=((0.0, 0.0), (0.0, 0.0), (0.0, 0.0), (0.0, 0.0), (0.0, 0.0), (1.0, 0.0), (1.0, 0.935455), (0.0, 0.935455), (0.0, 0.935455), (1.0, 0.935455), (1.0, 1.0), (0.0, 1.0), (0.0, 0.935455), (1.0, 0.935455), (1.0, 0.935455), (0.0, 0.935455), (0.0, 0.0), (0.0, 0.0), (0.0, 0.0), (0.0, 0.0), (0.0, 0.0), (0.0, 0.0), (0.0, 0.0), (0.0, 0.0),),
    material='window1',
    origin_offset=(-4.3840647, 0.0, 0.0),
)
PANELS["f2"] = Panel(
    name="f2",
    verts=((-0.498582, 2.730225, 0.0), (0.498582, 2.730225, 0.0), (-0.498582, 3.727388, 0.0), (0.498582, 3.727388, 0.0),),
    faces=((0, 1, 3, 2),),
    uvs=((0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0),),
    material='w2',
    origin_offset=(-4.1036839, -3.228924, 0.0),
)
PANELS["f3"] = Panel(
    name="f3",
    verts=((-0.500991, 2.727815, 0.0), (0.500991, 2.727815, 0.0), (-0.500991, 3.729797, 0.0), (0.500991, 3.729797, 0.0),),
    faces=((0, 1, 3, 2),),
    uvs=((0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0),),
    material='w3',
    origin_offset=(-4.1036839, -3.228924, 0.0),
)
PANELS["f4"] = Panel(
    name="f4",
    verts=((-0.500991, 2.727815, 0.0), (0.500991, 2.727815, 0.0), (-0.500991, 3.729797, 0.0), (0.500991, 3.729797, 0.0),),
    faces=((0, 1, 3, 2),),
    uvs=((0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0),),
    material='w4',
    origin_offset=(-4.1036839, -3.228924, 0.0),
)
PANELS["f5"] = Panel(
    name="f5",
    verts=((-0.500991, 2.727815, 0.0), (0.500991, 2.727815, 0.0), (-0.500991, 3.729797, 0.0), (0.500991, 3.729797, 0.0),),
    faces=((0, 1, 3, 2),),
    uvs=((0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0),),
    material='w5',
    origin_offset=(-4.1036839, -3.228924, 0.0),
)
PANELS["f6"] = Panel(
    name="f6",
    verts=((-0.500991, 2.727815, 0.0), (0.500991, 2.727815, 0.0), (-0.500991, 3.729797, 0.0), (0.500991, 3.729797, 0.0),),
    faces=((0, 1, 3, 2),),
    uvs=((0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0),),
    material='w7',
    origin_offset=(-4.1036839, -3.228924, 0.0),
)
PANELS["f7"] = Panel(
    name="f7",
    verts=((-0.500991, 2.727815, 0.0), (0.500991, 2.727815, 0.0), (-0.500991, 3.729797, 0.0), (0.500991, 3.729797, 0.0),),
    faces=((0, 1, 3, 2),),
    uvs=((0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0),),
    material='w6',
    origin_offset=(-4.1036839, -3.228924, 0.0),
)
PANELS["f8"] = Panel(
    name="f8",
    verts=((-0.500991, 2.727815, 0.0), (0.500991, 2.727815, 0.0), (-0.500991, 3.729797, 0.0), (0.500991, 3.729797, 0.0),),
    faces=((0, 1, 3, 2),),
    uvs=((0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0),),
    material='w8',
    origin_offset=(-4.1036839, -3.228924, 0.0),
)
PANELS["f9"] = Panel(
    name="f9",
    verts=((-0.500991, 2.727815, 0.0), (0.500991, 2.727815, 0.0), (-0.500991, 3.729797, 0.0), (0.500991, 3.729797, 0.0),),
    faces=((0, 1, 3, 2),),
    uvs=((0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0),),
    material='w9',
    origin_offset=(-4.1031399, -3.2251046, -1.6e-06),
)
PANELS["f10"] = Panel(
    name="f10",
    verts=((-0.500991, 2.727815, 0.0), (0.500991, 2.727815, 0.0), (-0.500991, 3.729797, 0.0), (0.500991, 3.729797, 0.0),),
    faces=((0, 1, 3, 2),),
    uvs=((0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0),),
    material='w10',
    origin_offset=(-4.1031399, -3.2251046, -1.6e-06),
)
PANELS["f11"] = Panel(
    name="f11",
    verts=((-0.500991, 2.727815, 0.0), (0.500991, 2.727815, 0.0), (-0.500991, 3.729797, 0.0), (0.500991, 3.729797, 0.0),),
    faces=((0, 1, 3, 2),),
    uvs=((0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0),),
    material='w11',
    origin_offset=(-4.1031399, -3.2251046, -1.6e-06),
)
PANELS["f12"] = Panel(
    name="f12",
    verts=((-0.500991, 2.727815, 0.0), (0.500991, 2.727815, 0.0), (-0.500991, 3.729797, 0.0), (0.500991, 3.729797, 0.0),),
    faces=((0, 1, 3, 2),),
    uvs=((0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0),),
    material='w12',
    origin_offset=(-4.1031399, -3.2251046, -1.6e-06),
)
PANELS["f13"] = Panel(
    name="f13",
    verts=((-0.500991, 2.727815, 0.0), (0.500991, 2.727815, 0.0), (-0.500991, 3.729797, 0.0), (0.500991, 3.729797, 0.0),),
    faces=((0, 1, 3, 2),),
    uvs=((0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0),),
    material='w13',
    origin_offset=(-4.1031399, -3.2251046, -1.6e-06),
)
PANELS["f14"] = Panel(
    name="f14",
    verts=((-0.500991, 2.727815, 0.0), (0.500991, 2.727815, 0.0), (-0.500991, 3.729797, 0.0), (0.500991, 3.729797, 0.0),),
    faces=((0, 1, 3, 2),),
    uvs=((0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0),),
    material='w14',
    origin_offset=(-4.1031399, -3.2251046, -1.6e-06),
)
PANELS["f15"] = Panel(
    name="f15",
    verts=((-0.500991, 2.727815, 0.0), (0.500991, 2.727815, 0.0), (-0.500991, 3.729797, 0.0), (0.500991, 3.729797, 0.0),),
    faces=((0, 1, 3, 2),),
    uvs=((0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0),),
    material='w15',
    origin_offset=(-4.1031399, -3.2251046, -1.6e-06),
)
PANELS["f16"] = Panel(
    name="f16",
    verts=((-0.500991, 2.727815, 0.0), (0.500991, 2.727815, 0.0), (-0.500991, 3.729797, 0.0), (0.500991, 3.729797, 0.0),),
    faces=((0, 1, 3, 2),),
    uvs=((0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0),),
    material='w16',
    origin_offset=(-4.1031399, -3.2251046, -1.6e-06),
)
PANELS["f17"] = Panel(
    name="f17",
    verts=((-0.500991, 2.727815, 0.0), (0.500991, 2.727815, 0.0), (-0.500991, 3.729797, 0.0), (0.500991, 3.729797, 0.0),),
    faces=((0, 1, 3, 2),),
    uvs=((0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0),),
    material='w17',
    origin_offset=(-4.1031399, -3.2251046, -1.6e-06),
)
PANELS["f18"] = Panel(
    name="f18",
    verts=((-0.500991, 2.727815, 0.0), (0.500991, 2.727815, 0.0), (-0.500991, 3.729797, 0.0), (0.500991, 3.729797, 0.0),),
    faces=((0, 1, 3, 2),),
    uvs=((0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0),),
    material='w18',
    origin_offset=(-4.1031399, -3.2251046, -1.6e-06),
)
PANELS["f19"] = Panel(
    name="f19",
    verts=((-0.500991, 2.727815, 0.0), (0.500991, 2.727815, 0.0), (-0.500991, 3.729797, 0.0), (0.500991, 3.729797, 0.0),),
    faces=((0, 1, 3, 2),),
    uvs=((0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0),),
    material='w19',
    origin_offset=(-4.1031399, -3.2251046, -1.6e-06),
)
PANELS["f20"] = Panel(
    name="f20",
    verts=((-0.500991, 2.727815, 0.0), (0.500991, 2.727815, 0.0), (-0.500991, 3.729797, 0.0), (0.500991, 3.729797, 0.0),),
    faces=((0, 1, 3, 2),),
    uvs=((0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0),),
    material='w20',
    origin_offset=(-4.1031399, -3.2251046, -1.6e-06),
)
PANELS["f21"] = Panel(
    name="f21",
    verts=((-0.500991, 2.727815, 0.0), (0.500991, 2.727815, 0.0), (-0.500991, 3.729797, 0.0), (0.500991, 3.729797, 0.0),),
    faces=((0, 1, 3, 2),),
    uvs=((0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0),),
    material='w21',
    origin_offset=(-4.1031399, -3.2251046, -1.6e-06),
)
PANELS["f22"] = Panel(
    name="f22",
    verts=((-0.500991, 2.727815, 0.0), (0.500991, 2.727815, 0.0), (-0.500991, 3.729797, 0.0), (0.500991, 3.729797, 0.0),),
    faces=((0, 1, 3, 2),),
    uvs=((0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0),),
    material='w22',
    origin_offset=(0.0, 0.0, 0.0),
)
PANELS["f23"] = Panel(
    name="f23",
    verts=((-0.500991, 2.727815, 0.0), (0.500991, 2.727815, 0.0), (-0.500991, 3.729797, 0.0), (0.500991, 3.729797, 0.0),),
    faces=((0, 1, 3, 2),),
    uvs=((0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0),),
    material='w23',
    origin_offset=(-4.1031399, -3.2251046, -1.6e-06),
)
PANELS["f24"] = Panel(
    name="f24",
    verts=((-0.500991, 2.727815, 0.0), (0.500991, 2.727815, 0.0), (-0.500991, 3.729797, 0.0), (0.500991, 3.729797, 0.0),),
    faces=((0, 1, 3, 2),),
    uvs=((0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0),),
    material='w24',
    origin_offset=(-4.1031399, -3.2251046, -1.6e-06),
)
PANELS["f25"] = Panel(
    name="f25",
    verts=((-0.500991, 2.727815, 0.0), (0.500991, 2.727815, 0.0), (-0.500991, 3.729797, 0.0), (0.500991, 3.729797, 0.0),),
    faces=((0, 1, 3, 2),),
    uvs=((0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0),),
    material='w25',
    origin_offset=(-4.1031399, -3.2251046, -1.6e-06),
)
PANELS["f26"] = Panel(
    name="f26",
    verts=((-0.500991, 2.727815, 0.0), (0.500991, 2.727815, 0.0), (-0.500991, 3.729797, 0.0), (0.500991, 3.729797, 0.0),),
    faces=((0, 1, 3, 2),),
    uvs=((0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0),),
    material='w26',
    origin_offset=(-4.1031399, -3.2251046, -1.6e-06),
)
PANELS["f27"] = Panel(
    name="f27",
    verts=((-0.500991, 2.727815, 0.0), (0.500991, 2.727815, 0.0), (-0.500991, 3.729797, 0.0), (0.500991, 3.729797, 0.0),),
    faces=((0, 1, 3, 2),),
    uvs=((0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0),),
    material='w27',
    origin_offset=(-4.1031399, -3.2251046, -1.6e-06),
)
PANELS["f28"] = Panel(
    name="f28",
    verts=((-0.500991, 2.727815, 0.0), (0.500991, 2.727815, 0.0), (-0.500991, 3.729797, 0.0), (0.500991, 3.729797, 0.0),),
    faces=((0, 1, 3, 2),),
    uvs=((0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0),),
    material='w28',
    origin_offset=(-4.1031399, -3.2251046, -1.6e-06),
)


def get(name: str) -> Panel:
    """Look up a captured panel by name (f1 .. f28)."""
    try:
        return PANELS[name]
    except KeyError:
        raise KeyError(f'no captured panel {name!r}; have {sorted(PANELS)}') from None


def quad(width: float = 1.0, height: float = 1.0,
         material: str | None = None, name: str = 'quad') -> Panel:
    """
    A clean single-quad panel in the captured panels' authoring convention.

    Lies flat in the XY plane spanning ``x in [0, height]`` (the storey
    direction) and ``y in [-width/2, +width/2]``, wound so its normal comes out
    facing -X once the graph stands it up -- the same orientation the captured
    panels have.

    There is no baked-in origin offset, so it lands at ``z in [0, height]`` with
    ``base_z=0`` and composes predictably at any size.
    """
    hw = width / 2.0
    return Panel(
        name=name,
        verts=((0.0, -hw, 0.0), (height, -hw, 0.0),
               (0.0, hw, 0.0), (height, hw, 0.0)),
        faces=((0, 1, 3, 2),),
        uvs=((0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0)),
        material=material,
    )
