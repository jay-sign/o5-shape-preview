"""
Direct mesh construction -- the same building, no Geometry Nodes.

Everything the node graph does is a small amount of linear algebra, so it can be
evaluated in Python and written straight into a mesh.  That is what this module
does.  It is useful when you want the geometry without a modifier stack (export
pipelines, headless batch generation, or feeding a mesh to something that cannot
evaluate a depsgraph), and it doubles as an independent check on the node-based
path: two implementations agreeing is much stronger evidence than one.

The transform chain, per wall panel copy *k*:

    v_world = Rz(placement.rotation_z) @ (R_align @ v_panel + (0, 0, k*h))
              + (placement.x, placement.y, placement.z)

and per slab copy *k*:

    v_world = scale * v_cube + slab.translation + (0, 0, k*h)

``R_align`` is what the graph's *Align Euler to Vector* node produces: the minimal
rotation taking the panel's local +X onto +Z, which is how panels modelled lying
flat end up standing upright.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import bpy          # must come first: the bpy module initialises bmesh's C side
import bmesh
import mathutils

from . import facades, presets
from .facades import Panel
from .presets import BuildingPreset, SlabPlacement, WallPlacement

#: Unit cube corners in the order Blender's Cube node emits them.
_CUBE_CORNERS = (
    (-1, -1, -1), (-1, -1, 1), (-1, 1, -1), (-1, 1, 1),
    (1, -1, -1), (1, -1, 1), (1, 1, -1), (1, 1, 1),
)
#: Quad faces of that cube, outward-facing.
_CUBE_FACES = (
    (0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1),
    (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3),
)


def align_rotation(axis: str = "X",
                   target=(0.0, 0.0, 1.0)) -> mathutils.Matrix:
    """
    The rotation *Align Euler to Vector* applies, as a 3x3 matrix.

    Rotates the named local axis onto *target* by the shortest path (pivot 'AUTO'),
    which for the default axis='X', target=+Z is -90 degrees about +Y.
    """
    src = {"X": mathutils.Vector((1.0, 0.0, 0.0)),
           "Y": mathutils.Vector((0.0, 1.0, 0.0)),
           "Z": mathutils.Vector((0.0, 0.0, 1.0))}[axis.upper()]
    dst = mathutils.Vector(target)
    if dst.length < 1e-9:
        return mathutils.Matrix.Identity(3)
    dst.normalize()
    dot = max(-1.0, min(1.0, src.dot(dst)))
    if dot > 1.0 - 1e-9:
        return mathutils.Matrix.Identity(3)
    if dot < -1.0 + 1e-9:                     # antiparallel: any perpendicular axis
        perp = src.orthogonal()
        return mathutils.Matrix.Rotation(math.pi, 3, perp)
    cross = src.cross(dst)
    cross.normalize()
    return mathutils.Matrix.Rotation(math.acos(dot), 3, cross)


def line_points(count: int, offset=(0.0, 0.0, 1.0),
                start=(0.0, 0.0, 0.0)) -> list[mathutils.Vector]:
    """The Mesh Line node in 'Offset' / 'Total' mode."""
    s = mathutils.Vector(start)
    o = mathutils.Vector(offset)
    return [s + o * i for i in range(max(0, int(count)))]


@dataclass
class MeshData:
    """Plain vertex/face/uv/material-index buffers, ready for bmesh or from_pydata."""

    verts: list[tuple[float, float, float]]
    faces: list[tuple[int, ...]]
    uvs: list[tuple[float, float]]                    # per face corner
    face_materials: list[int]
    materials: list[str | None]

    def __len__(self) -> int:
        return len(self.verts)

    def extend(self, other: "MeshData") -> None:
        """Append *other*, remapping its indices and material slots."""
        base = len(self.verts)
        slot_map = {}
        for i, name in enumerate(other.materials):
            if name in self.materials:
                slot_map[i] = self.materials.index(name)
            else:
                slot_map[i] = len(self.materials)
                self.materials.append(name)
        self.verts.extend(other.verts)
        self.faces.extend(tuple(i + base for i in f) for f in other.faces)
        self.uvs.extend(other.uvs)
        self.face_materials.extend(slot_map[m] for m in other.face_materials)


def _panel_copies(panel: Panel, placement: WallPlacement, floors: int,
                  floor_height: float, *, use_origin_offset: bool = True,
                  align_axis: str = "X",
                  align_target=(0.0, 0.0, 1.0)) -> MeshData:
    """One stacked column of panels, in final coordinates."""
    src = panel.world_verts() if use_origin_offset else list(panel.verts)
    R_align = align_rotation(align_axis, align_target)
    R_place = mathutils.Matrix.Rotation(placement.rotation_z, 3, "Z")
    t = mathutils.Vector(placement.translation)

    aligned = [R_align @ mathutils.Vector(v) for v in src]
    verts, faces, uvs, fmats = [], [], [], []
    for k in range(max(0, int(floors))):
        point = mathutils.Vector((0.0, 0.0, k * floor_height))
        base = len(verts)
        for v in aligned:
            w = R_place @ (v + point) + t
            verts.append((w.x, w.y, w.z))
        cursor = 0
        for f in panel.faces:
            faces.append(tuple(i + base for i in f))
            fmats.append(0)
            for corner in range(len(f)):
                idx = cursor + corner
                uvs.append(panel.uvs[idx] if idx < len(panel.uvs) else (0.0, 0.0))
            cursor += len(f)
    return MeshData(verts, faces, uvs, fmats, [panel.material])


def _slab_copies(slab: SlabPlacement, count: int, floor_height: float, *,
                 empty_slot: bool = True) -> MeshData:
    """The slab/roof box, repeated *count* times up the Z axis."""
    sx, sy, sz = (s * k / 2.0 for s, k in zip(slab.size, slab.scale))
    t = mathutils.Vector(slab.translation)

    # The Cube node emits geometry with no material, and the graph's Set Material
    # then appends one -- so the realized mesh gets an unused empty slot ahead of
    # the slab's material.  It is invisible (no polygon points at it) but it does
    # shift every later slot index, so it is reproduced by default.  Pass
    # empty_slot=False for a tidy slot list instead of a faithful one.
    if empty_slot and slab.material is not None:
        mats: list[str | None] = [None, slab.material]
        slot = 1
    else:
        mats = [slab.material]
        slot = 0

    verts, faces, uvs, fmats = [], [], [], []
    for k in range(max(0, int(count))):
        dz = k * floor_height
        base = len(verts)
        for cx, cy, cz in _CUBE_CORNERS:
            verts.append((cx * sx + t.x, cy * sy + t.y, cz * sz + t.z + dz))
        for f in _CUBE_FACES:
            faces.append(tuple(i + base for i in f))
            fmats.append(slot)
            uvs.extend([(0.0, 0.0)] * len(f))
    return MeshData(verts, faces, uvs, fmats, mats)


def build_mesh_data(preset: BuildingPreset, floors: int = 2, *,
                    floor_height: float = presets.FLOOR_HEIGHT,
                    panel: Panel | None = None,
                    include_orphan_walls: bool = False,
                    use_origin_offset: bool = True,
                    empty_slot: bool = True) -> MeshData:
    """
    Evaluate a preset into flat mesh buffers.

    Branch order follows the recorded Join Geometry order, so the material slot
    list matches what the original node graph produces.
    """
    panel = panel or facades.get(preset.panel)
    walls = list(preset.walls)
    if include_orphan_walls:
        walls += list(preset.orphan_walls)

    branches: list[tuple[int, MeshData]] = []
    for w in walls:
        branches.append((w.order,
                         _panel_copies(panel, w, floors, floor_height,
                                       use_origin_offset=use_origin_offset)))
    if preset.slab is not None:
        n = floors if preset.slab.points is None else preset.slab.points
        branches.append((preset.slab.order,
                         _slab_copies(preset.slab, n, floor_height,
                                      empty_slot=empty_slot)))

    out = MeshData([], [], [], [], [])
    for _, data in sorted(branches, key=lambda b: b[0]):
        out.extend(data)
    return out


def to_mesh(data: MeshData, name: str, *,
            uv_name: str = "UVMap") -> bpy.types.Mesh:
    """Write mesh buffers into a Blender mesh datablock via bmesh."""
    me = bpy.data.meshes.new(name)
    bm = bmesh.new()
    bverts = [bm.verts.new(v) for v in data.verts]
    bm.verts.index_update()
    uv_layer = bm.loops.layers.uv.new(uv_name)

    cursor = 0
    for f, mat_index in zip(data.faces, data.face_materials):
        try:
            face = bm.faces.new([bverts[i] for i in f])
        except ValueError:
            cursor += len(f)                       # duplicate face, skip it
            continue
        face.material_index = mat_index
        for corner, loop in enumerate(face.loops):
            idx = cursor + corner
            if idx < len(data.uvs):
                loop[uv_layer].uv = data.uvs[idx]
        cursor += len(f)

    bm.to_mesh(me)
    bm.free()
    me.update()
    return me


def build_object(preset: BuildingPreset, floors: int = 2, *,
                 name: str | None = None,
                 collection: bpy.types.Collection | None = None,
                 texture_dir: str | None = None,
                 with_materials: bool = True,
                 **kwargs) -> bpy.types.Object:
    """
    Build a finished mesh object for *preset* with no Geometry Nodes involved.

    Extra keyword arguments go to :func:`build_mesh_data` (``panel``,
    ``floor_height``, ``include_orphan_walls``, ``use_origin_offset``).
    """
    from . import materials as mats

    data = build_mesh_data(preset, floors, **kwargs)
    me = to_mesh(data, name or f"{preset.name} mesh")
    for mat_name in data.materials:
        me.materials.append(
            mats.ensure(mat_name, texture_dir=texture_dir)
            if (with_materials and mat_name) else None)

    obj = bpy.data.objects.new(name or preset.name, me)
    (collection or bpy.context.scene.collection).objects.link(obj)
    return obj
