"""
The building generator.

This is the clean rewrite of the source file's workflow: a parametric Geometry
Nodes graph built from scratch in Python, driven by a :class:`~.presets.BuildingPreset`
(or by placements you supply yourself).

Two differences from the original, both deliberate:

* **Floors is a real group input.**  The original hard-codes the floor count inside
  a Mesh Line node, so its addon has to reach into
  ``modifier.node_group.nodes['Mesh Line'].inputs[0]`` to change it.  Here it is an
  interface socket, so it shows up in the modifier panel, can be driven or keyframed,
  and different objects sharing the graph can have different floor counts.
* **One graph, N objects.**  The original duplicates the whole graph 29 times.  This
  builds one graph per distinct *shape*, and objects reference it.

Usage::

    from buildings import BuildingGenerator

    gen = BuildingGenerator.from_preset("Building 7", floors=8)
    obj = gen.build()                      # Geometry Nodes object
    mesh_obj = gen.build_mesh()            # same geometry, no modifier

    # or go off-preset entirely
    from buildings import WallPlacement, SlabPlacement, facades
    gen = BuildingGenerator(
        walls=[WallPlacement(0, 0), WallPlacement(1, 0)],
        panel=facades.quad(material="w6"),
        base_z=0.0,
        floors=12,
    )
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field

import bpy
import mathutils

from . import direct, facades, materials, presets
from .facades import Panel
from .presets import BuildingPreset, SlabPlacement, WallPlacement

#: Name of the collection the generator parks its panel source objects in.
SOURCE_COLLECTION = "building_panels"


@dataclass
class BuildingGenerator:
    """
    Turns placements + a panel into a building.

    Construct directly for a custom building, or use :meth:`from_preset` for one of
    the 29 recovered from the source file.
    """

    walls: list[WallPlacement] = field(default_factory=list)
    slab: SlabPlacement | None = None
    panel: Panel | None = None
    floors: int = 2
    floor_height: float = presets.FLOOR_HEIGHT
    base_z: float | None = None
    preset: BuildingPreset | None = None
    include_orphan_walls: bool = False
    texture_dir: str | None = None
    with_materials: bool = True

    # ------------------------------------------------------------------ factories
    @classmethod
    def from_preset(cls, preset, floors: int = 2, **kwargs) -> "BuildingGenerator":
        """
        Build a generator for one of the recovered presets.

        *preset* may be a display name ('Building 7'), an index (7), a node group
        name ('b7'), or a :class:`BuildingPreset`.
        """
        p = presets.get(preset)
        return cls(walls=list(p.walls), slab=p.slab,
                   panel=facades.get(p.panel), floors=floors, preset=p, **kwargs)

    @classmethod
    def box(cls, width: int = 2, depth: int = 2, floors: int = 3,
            panel: Panel | None = None, material: str | None = "w6",
            bay: float = 1.0, **kwargs) -> "BuildingGenerator":
        """
        A rectangular tower of *width* x *depth* panel bays -- the shape every
        preset is a variation of, generated instead of recorded.

        The footprint is ``[0, width*bay] x [0, depth*bay]``, with one panel per
        bay on each of the four sides and normals facing outward.  This is the
        part the original file cannot do: it has 29 fixed footprints, all 1x1 or
        2x1.

        An aligned panel stands in the YZ plane with its normal along -X, so the
        Z rotations are 0 (west), pi (east), pi/2 (south) and -pi/2 (north).
        """
        panel = panel or facades.quad(width=bay, height=1.0, material=material)
        walls: list[WallPlacement] = []
        for j in range(depth):
            cy = (j + 0.5) * bay
            walls.append(WallPlacement(0.0, cy, 0.0, 0.0))                 # west
            walls.append(WallPlacement(width * bay, cy, math.pi, 0.0))     # east
        for i in range(width):
            cx = (i + 0.5) * bay
            walls.append(WallPlacement(cx, 0.0, math.pi / 2, 0.0))         # south
            walls.append(WallPlacement(cx, depth * bay, -math.pi / 2, 0.0))  # north
        walls = [WallPlacement(w.x, w.y, w.rotation_z, w.z, k)
                 for k, w in enumerate(walls)]
        slab = SlabPlacement(
            size=(width * bay, depth * bay, 0.1),
            translation=(width * bay / 2.0, depth * bay / 2.0, 0.0),
            scale=(1.0, 1.0, 1.0), points=None, material=material,
            order=len(walls))
        return cls(walls=walls, slab=slab, panel=panel, floors=floors,
                   base_z=0.0, **kwargs)

    # ------------------------------------------------------------------ properties
    @property
    def effective_walls(self) -> list[WallPlacement]:
        """Wall placements to build, with *base_z* applied if it was overridden."""
        walls = list(self.walls)
        if self.include_orphan_walls and self.preset is not None:
            walls += list(self.preset.orphan_walls)
        if self.base_z is None:
            return sorted(walls, key=lambda w: w.order)
        return sorted((WallPlacement(w.x, w.y, w.rotation_z, self.base_z, w.order)
                       for w in walls), key=lambda w: w.order)

    @property
    def active_panel(self) -> Panel:
        if self.panel is not None:
            return self.panel
        if self.preset is not None:
            return facades.get(self.preset.panel)
        return facades.quad()

    def predicted_counts(self) -> tuple[int, int]:
        """(vertices, faces) the built geometry should have."""
        p = self.active_panel
        nv, nf = len(p.verts), len(p.faces)
        v = nv * self.floors * len(self.effective_walls)
        f = nf * self.floors * len(self.effective_walls)
        if self.slab is not None:
            n = self.floors if self.slab.points is None else self.slab.points
            v += 8 * n
            f += 6 * n
        return v, f

    # ------------------------------------------------------------------ GN path
    def build_panel_source(self, *, collection_name: str | None = None
                           ) -> bpy.types.Collection:
        """
        Create the panel object the graph instances, inside its own collection.

        The graph reads it through Collection Info with ``transform_space='ORIGINAL'``,
        which is what bakes the object's transform into every instance -- so the panel
        object is placed at the panel's ``origin_offset``.
        """
        panel = self.active_panel
        cname = collection_name or f"{SOURCE_COLLECTION}_{panel.name}"
        coll = bpy.data.collections.get(cname) or bpy.data.collections.new(cname)

        oname = f"panel_{panel.name}"
        obj = bpy.data.objects.get(oname)
        if obj is None:
            me = bpy.data.meshes.new(oname)
            me.from_pydata([tuple(v) for v in panel.verts],
                           [], [tuple(f) for f in panel.faces])
            me.update()
            if panel.uvs:
                layer = me.uv_layers.new(name="UVMap")
                data = layer.uv if hasattr(layer, "uv") else layer.data
                for i, uv in enumerate(panel.uvs):
                    if i >= len(data):
                        break
                    t = data[i]
                    if hasattr(t, "vector"):
                        t.vector = uv
                    else:
                        t.uv = uv
            me.materials.append(
                materials.ensure(panel.material, texture_dir=self.texture_dir)
                if (self.with_materials and panel.material) else None)
            obj = bpy.data.objects.new(oname, me)
            obj.location = panel.origin_offset
        if obj.name not in coll.objects:
            coll.objects.link(obj)
        return coll

    def build_node_group(self, name: str | None = None) -> bpy.types.NodeTree:
        """
        Build the parametric Geometry Nodes graph.

        Interface: ``Geometry`` in/out (pass-through, unused -- the graph generates
        its own geometry, exactly as the original does), plus ``Floors`` and
        ``Floor Height``.
        """
        panel = self.active_panel
        tname = name or (f"gen_{self.preset.node_group}" if self.preset
                         else f"gen_{panel.name}_{len(self.effective_walls)}w")
        tree = bpy.data.node_groups.get(tname)
        if tree is not None:
            return tree
        tree = bpy.data.node_groups.new(tname, "GeometryNodeTree")

        iface = tree.interface
        iface.new_socket("Geometry", in_out="INPUT", socket_type="NodeSocketGeometry")
        s = iface.new_socket("Floors", in_out="INPUT", socket_type="NodeSocketInt")
        s.default_value, s.min_value, s.max_value = self.floors, 1, 512
        s = iface.new_socket("Floor Height", in_out="INPUT",
                             socket_type="NodeSocketFloat")
        s.default_value = self.floor_height
        iface.new_socket("Geometry", in_out="OUTPUT",
                         socket_type="NodeSocketGeometry")

        nodes, links = tree.nodes, tree.links
        gin = nodes.new("NodeGroupInput")
        gin.location = (-1100, 0)
        gout = nodes.new("NodeGroupOutput")
        gout.location = (700, 0)
        join = nodes.new("GeometryNodeJoinGeometry")
        join.location = (500, 0)
        links.new(join.outputs["Geometry"], gout.inputs["Geometry"])

        # Floors -> Mesh Line of stacked points, one per storey.
        combine = nodes.new("ShaderNodeCombineXYZ")
        combine.location = (-900, -160)
        links.new(gin.outputs["Floor Height"], combine.inputs["Z"])

        line = nodes.new("GeometryNodeMeshLine")
        line.location = (-720, -80)
        line.mode = "OFFSET"
        line.count_mode = "TOTAL"
        links.new(gin.outputs["Floors"], line.inputs["Count"])
        links.new(combine.outputs["Vector"], line.inputs["Offset"])

        # Panel source + the rotation that stands it upright.
        coll = self.build_panel_source()
        info = nodes.new("GeometryNodeCollectionInfo")
        info.location = (-720, 220)
        info.transform_space = "ORIGINAL"
        info.inputs["Collection"].default_value = coll
        info.inputs["Separate Children"].default_value = False

        align = nodes.new("FunctionNodeAlignEulerToVector")
        align.location = (-720, 400)
        align.axis = "X"
        align.pivot_axis = "AUTO"
        align.inputs["Factor"].default_value = 1.0
        align.inputs["Vector"].default_value = (0.0, 0.0, 1.0)

        # Build every branch first, then wire them into the Join Geometry socket
        # last-to-first (see _link_branches for why the order is inverted).
        branches: list[tuple[int, bpy.types.NodeSocket]] = []

        y = 300
        for i, w in enumerate(self.effective_walls):
            iop = nodes.new("GeometryNodeInstanceOnPoints")
            iop.location = (-400, y)
            links.new(line.outputs["Mesh"], iop.inputs["Points"])
            links.new(info.outputs["Instances"], iop.inputs["Instance"])
            links.new(align.outputs["Rotation"], iop.inputs["Rotation"])

            xf = nodes.new("GeometryNodeTransform")
            xf.location = (-180, y)
            xf.label = f"wall {i}"
            _set_socket(xf, "Translation", w.translation)
            _set_socket(xf, "Rotation", (0.0, 0.0, w.rotation_z))
            links.new(iop.outputs["Instances"], xf.inputs["Geometry"])
            branches.append((w.order, xf.outputs["Geometry"]))
            y -= 180

        if self.slab is not None:
            branches.append((self.slab.order,
                             self._add_slab_branch(tree, gin, line, y)))

        _link_branches(tree, branches, join)
        return tree

    def _add_slab_branch(self, tree, gin, line, y: float) -> bpy.types.NodeSocket:
        """Cube -> Store Named Attribute -> Set Material -> Transform -> Instance."""
        nodes, links = tree.nodes, tree.links
        slab = self.slab

        cube = nodes.new("GeometryNodeMeshCube")
        cube.location = (-720, y)
        _set_socket(cube, "Size", slab.size)
        for sock in ("Vertices X", "Vertices Y", "Vertices Z"):
            _set_socket(cube, sock, 2)

        # The original also stores the cube's UV map into a named attribute here.
        # It is never read back (no shader reads 'uv_map'), so it is reproduced only
        # when a material is present, purely for parity.
        tail = cube.outputs["Mesh"]
        if self.with_materials and slab.material:
            store = nodes.new("GeometryNodeStoreNamedAttribute")
            store.location = (-540, y)
            store.data_type = "FLOAT_VECTOR"
            store.domain = "CORNER"
            _set_socket(store, "Name", "uv_map")
            links.new(tail, store.inputs["Geometry"])
            uv_out = cube.outputs.get("UV Map")
            if uv_out is not None:
                links.new(uv_out, store.inputs["Value"])
            tail = store.outputs["Geometry"]

            setmat = nodes.new("GeometryNodeSetMaterial")
            setmat.location = (-360, y)
            setmat.inputs["Material"].default_value = materials.ensure(
                slab.material, texture_dir=self.texture_dir)
            links.new(tail, setmat.inputs["Geometry"])
            tail = setmat.outputs["Geometry"]

        xf = nodes.new("GeometryNodeTransform")
        xf.location = (-180, y)
        xf.label = "slab"
        _set_socket(xf, "Translation", slab.translation)
        _set_socket(xf, "Scale", slab.scale)
        links.new(tail, xf.inputs["Geometry"])

        iop = nodes.new("GeometryNodeInstanceOnPoints")
        iop.location = (40, y)
        links.new(xf.outputs["Geometry"], iop.inputs["Instance"])

        if slab.points is None:
            links.new(line.outputs["Mesh"], iop.inputs["Points"])
        else:
            # The original pins 16 of the 29 slabs to a fixed count, so the roof cap
            # does not multiply with the floor count.
            fixed = nodes.new("GeometryNodeMeshLine")
            fixed.location = (-180, y - 200)
            fixed.label = f"slab points ({slab.points})"
            fixed.mode = "OFFSET"
            fixed.count_mode = "TOTAL"
            _set_socket(fixed, "Count", slab.points)
            _set_socket(fixed, "Offset", (0.0, 0.0, self.floor_height))
            links.new(fixed.outputs["Mesh"], iop.inputs["Points"])

        return iop.outputs["Instances"]

    def build(self, name: str | None = None, *,
              collection: bpy.types.Collection | None = None,
              realize: bool = False,
              node_group: bpy.types.NodeTree | None = None) -> bpy.types.Object:
        """
        Create an object carrying the generated graph as a Geometry Nodes modifier.

        The graph outputs *instances*; set ``realize=True`` to append a Realize
        Instances node so the result is a plain mesh (needed for exporters, boolean
        modifiers, and anything that measures vertices).
        """
        tree = node_group or self.build_node_group()
        if realize:
            tree = _with_realize(tree)

        oname = name or (self.preset.name if self.preset else "Building")
        obj = bpy.data.objects.new(oname, bpy.data.meshes.new(f"{oname} base"))
        (collection or bpy.context.scene.collection).objects.link(obj)

        mod = obj.modifiers.new("GeometryNodes", "NODES")
        mod.node_group = tree
        self.set_floors(obj, self.floors)
        return obj

    # ------------------------------------------------------------------ mesh path
    def build_mesh(self, name: str | None = None, *,
                   collection: bpy.types.Collection | None = None
                   ) -> bpy.types.Object:
        """Same geometry, evaluated in Python -- no modifier. See :mod:`.direct`."""
        preset = self.preset or BuildingPreset(
            name=name or "Building", node_group="", panel=self.active_panel.name,
            collection="", walls=tuple(self.walls), slab=self.slab)
        walls = tuple(self.effective_walls)
        preset = BuildingPreset(
            name=preset.name, node_group=preset.node_group,
            panel=self.active_panel.name, collection=preset.collection,
            walls=walls, orphan_walls=(), slab=self.slab)
        return direct.build_object(
            preset, self.floors, name=name or preset.name, collection=collection,
            texture_dir=self.texture_dir, with_materials=self.with_materials,
            panel=self.active_panel, floor_height=self.floor_height)

    # ------------------------------------------------------------------ parameters
    @staticmethod
    def set_floors(obj: bpy.types.Object, floors: int) -> None:
        """
        Set the floor count on a built object.

        Works for graphs built here (a real ``Floors`` socket) and for the original's
        graphs (a hard-coded Mesh Line count), so it can drive either.
        """
        mod = next((m for m in obj.modifiers if m.type == "NODES"), None)
        if mod is None or mod.node_group is None:
            raise ValueError(f"{obj.name!r} has no Geometry Nodes modifier")
        for item in mod.node_group.interface.items_tree:
            if getattr(item, "in_out", None) == "INPUT" and item.name == "Floors":
                mod[item.identifier] = int(floors)
                obj.update_tag()
                return
        line = mod.node_group.nodes.get("Mesh Line")
        if line is not None:
            line.inputs["Count"].default_value = int(floors)
            obj.update_tag()
            return
        raise ValueError(f"no 'Floors' input and no 'Mesh Line' node in "
                         f"{mod.node_group.name!r}")

    @staticmethod
    def get_floors(obj: bpy.types.Object) -> int:
        mod = next((m for m in obj.modifiers if m.type == "NODES"), None)
        if mod is None or mod.node_group is None:
            raise ValueError(f"{obj.name!r} has no Geometry Nodes modifier")
        for item in mod.node_group.interface.items_tree:
            if getattr(item, "in_out", None) == "INPUT" and item.name == "Floors":
                return int(mod[item.identifier])
        line = mod.node_group.nodes.get("Mesh Line")
        if line is not None:
            return int(line.inputs["Count"].default_value)
        raise ValueError("no floor parameter found")


# ---------------------------------------------------------------------- helpers

def _link_branches(tree, branches: list, join) -> None:
    """
    Wire branches into a Join Geometry multi-input socket in a chosen order.

    Join Geometry evaluates its links in *descending* ``multi_input_sort_id``, and
    Blender hands that id out in link-creation order -- so to make branch 0 come
    first, its link has to be created *last*.  Getting this backwards is invisible
    in the viewport but silently permutes the realized mesh's material slots.

    *branches* is a list of ``(order, output_socket)``; ``order`` is the 0-based
    evaluation rank recorded from the original graph.
    """
    for _, socket in sorted(branches, key=lambda b: -b[0]):
        tree.links.new(socket, join.inputs[0])


def _set_socket(node, name: str, value) -> None:
    """Set a socket default by name, tolerating renames between versions."""
    sock = node.inputs.get(name)
    if sock is None:
        return
    try:
        if hasattr(sock.default_value, "__len__") and not isinstance(value, str):
            for i in range(min(len(sock.default_value), len(value))):
                sock.default_value[i] = value[i]
        else:
            sock.default_value = value
    except Exception:
        pass


def _with_realize(tree: bpy.types.NodeTree) -> bpy.types.NodeTree:
    """Append Realize Instances before the group output (idempotent)."""
    if tree.nodes.get("Realize Instances") is not None:
        return tree
    out = next((n for n in tree.nodes if n.bl_idname == "NodeGroupOutput"), None)
    if out is None:
        return tree
    link = next((l for l in tree.links if l.to_node == out), None)
    if link is None:
        return tree
    src = link.from_socket
    rz = tree.nodes.new("GeometryNodeRealizeInstances")
    rz.name = "Realize Instances"
    rz.location = (out.location.x - 200, out.location.y)
    tree.links.remove(link)
    tree.links.new(src, rz.inputs[0])
    tree.links.new(rz.outputs[0], out.inputs[0])
    return tree


def build_all_presets(*, floors: int = 3, spacing: float = 3.0,
                      per_row: int = 6, realize: bool = False,
                      texture_dir: str | None = None,
                      collection: bpy.types.Collection | None = None
                      ) -> list[bpy.types.Object]:
    """Lay every preset out on a grid -- handy for eyeballing all 29 at once."""
    objs = []
    for i, name in enumerate(presets.PRESET_ORDER):
        gen = BuildingGenerator.from_preset(name, floors=floors,
                                            texture_dir=texture_dir)
        obj = gen.build(collection=collection, realize=realize)
        obj.location = ((i % per_row) * spacing, (i // per_row) * spacing, 0.0)
        objs.append(obj)
    return objs
