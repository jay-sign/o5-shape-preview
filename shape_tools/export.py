"""glTF export utilities and shader/UV repair for Blender assets.

Separated from scene.py to keep scene helpers clean and focused.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any
import bpy


def _wants_uv_rewire(node_tree, seen: set[str] | None = None) -> bool:
    """Does this shader graph feed an image texture from an Attribute node?"""
    seen = seen if seen is not None else set()
    if node_tree is None or node_tree.name in seen:
        return False
    seen.add(node_tree.name)
    for node in node_tree.nodes:
        if node.type == "TEX_IMAGE":
            vec = node.inputs.get("Vector")
            if vec is not None and vec.links:
                src = vec.links[0].from_node
                if src.type == "ATTRIBUTE" and src.attribute_type == "GEOMETRY":
                    return True
        elif node.type == "GROUP" and _wants_uv_rewire(node.node_tree, seen):
            return True
    return False


def _rewire_uv(node_tree, uv_name: str, owned: list) -> None:
    """Swap Attribute-node UV lookups for real UV Map nodes, in place."""
    for node in list(node_tree.nodes):
        if node.type == "GROUP":
            if _wants_uv_rewire(node.node_tree):
                node.node_tree = node.node_tree.copy()
                owned.append(node.node_tree)
                _rewire_uv(node.node_tree, uv_name, owned)
            continue
        if node.type != "TEX_IMAGE":
            continue
        vec = node.inputs.get("Vector")
        if vec is None or not vec.links:
            continue
        link = vec.links[0]
        src = link.from_node
        if src.type != "ATTRIBUTE" or src.attribute_type != "GEOMETRY":
            continue
        uv_node = node_tree.nodes.new("ShaderNodeUVMap")
        uv_node.uv_map = uv_name
        uv_node.location = (src.location.x, src.location.y - 140)
        node_tree.links.remove(link)
        node_tree.links.new(uv_node.outputs["UV"], vec)


def _promote_uv_attribute(me: bpy.types.Mesh) -> str | None:
    """Turn a corner-domain 3D vector attribute into a real UV layer."""
    if me.uv_layers:
        return me.uv_layers[0].name
    candidate = None
    for attr in me.attributes:
        if attr.domain != "CORNER" or attr.name.startswith("."):
            continue
        if attr.data_type != "FLOAT_VECTOR":
            continue
        candidate = attr
        if "uv" in attr.name.lower():
            break
    if candidate is None:
        return None

    name = candidate.name
    count = len(me.loops)
    raw = [0.0] * (count * 3)
    candidate.data.foreach_get("vector", raw)
    flat = [0.0] * (count * 2)
    flat[0::2] = raw[0::3]
    flat[1::2] = raw[1::3]

    me.attributes.remove(candidate)
    uv = me.uv_layers.new(name=name, do_init=False)
    uv.data.foreach_set("uv", flat)
    return uv.name


def _active_output(node_tree):
    """The Material Output the renderer (and the exporter) actually follows."""
    outputs = [n for n in node_tree.nodes if n.type == "OUTPUT_MATERIAL"]
    for node in outputs:
        if node.is_active_output:
            return node
    return outputs[0] if outputs else None


def _principled_surface(mat) -> bool:
    """Is the active output driven by a Principled BSDF?"""
    out = _active_output(mat.node_tree)
    if out is None:
        return False
    surface = out.inputs.get("Surface")
    if surface is None or not surface.links:
        return False
    return surface.links[0].from_node.type == "BSDF_PRINCIPLED"


def _pick_base_image(node_tree):
    """The image node most likely to be the colour map, top level only."""
    images = [n for n in node_tree.nodes if n.type == "TEX_IMAGE" and n.image]
    if not images:
        return None
    for hint in ("diff", "albedo", "base", "color", "colour", "leaves", "leaf"):
        for node in images:
            if hint in node.image.name.lower() or hint in node.label.lower():
                return node
    return images[0]


_COLOR_HINTS = ("main color", "base color", "diffuse color", "albedo", "color")
_DEAD_COLORS = {(0.0, 0.0, 0.0), (1.0, 1.0, 1.0), (0.5, 0.5, 0.5), (0.8, 0.8, 0.8)}


def _find_base_color(node_tree, seen: set[str] | None = None):
    """Best guess at what colour a graph the exporter cannot read is going for."""
    seen = seen if seen is not None else set()
    if node_tree is None or node_tree.name in seen:
        return None
    seen.add(node_tree.name)
    for hint in _COLOR_HINTS:
        for node in node_tree.nodes:
            for sock in node.inputs:
                if sock.type != "RGBA" or sock.links:
                    continue
                if hint not in sock.name.lower():
                    continue
                value = tuple(sock.default_value)[:3]
                if tuple(round(c, 3) for c in value) in _DEAD_COLORS:
                    continue
                return value
    for node in node_tree.nodes:
        if node.type == "GROUP":
            found = _find_base_color(node.node_tree, seen)
            if found is not None:
                return found
    return None


def _is_alpha_mask(image_node) -> bool:
    """Is this image a cut-out mask rather than a colour map?"""
    out = image_node.outputs.get("Color")
    if out is None:
        return False
    return any(
        link.to_node.type == "MIX_SHADER" and link.to_socket.name in ("Fac", "Factor")
        for link in out.links
    )


def _graft_gltf_surface(mat, uv_name: str) -> bool:
    """Give ``mat`` a Principled BSDF the exporter can read."""
    node_tree = mat.node_tree
    image_node = _pick_base_image(node_tree)
    color = _find_base_color(node_tree)
    if image_node is None and color is None:
        return False

    for node in node_tree.nodes:
        if node.type == "OUTPUT_MATERIAL":
            node.is_active_output = False

    anchor = image_node.location if image_node is not None else (0.0, 0.0)
    bsdf = node_tree.nodes.new("ShaderNodeBsdfPrincipled")
    out = node_tree.nodes.new("ShaderNodeOutputMaterial")
    out.is_active_output = True
    bsdf.location = (anchor[0] + 340, anchor[1] - 420)
    out.location = (bsdf.location.x + 320, bsdf.location.y)
    node_tree.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    mask = image_node is not None and _is_alpha_mask(image_node)
    if color is not None:
        bsdf.inputs["Base Color"].default_value = (*color, 1.0)
    if image_node is not None and not mask:
        node_tree.links.new(image_node.outputs["Color"], bsdf.inputs["Base Color"])

    if image_node is not None:
        vector = image_node.inputs.get("Vector")
        if vector is not None and not vector.links:
            uv_node = node_tree.nodes.new("ShaderNodeUVMap")
            uv_node.uv_map = uv_name
            uv_node.location = (anchor[0] - 300, anchor[1])
            node_tree.links.new(uv_node.outputs["UV"], vector)

        alpha = bsdf.inputs.get("Alpha")
        if alpha is not None:
            if mask:
                step = node_tree.nodes.new("ShaderNodeMath")
                step.operation = "GREATER_THAN"
                step.inputs[1].default_value = 0.5
                step.location = (anchor[0] + 160, anchor[1] - 260)
                node_tree.links.new(image_node.outputs["Color"], step.inputs[0])
                node_tree.links.new(step.outputs["Value"], alpha)
            elif image_node.image.depth in (32, 64):
                node_tree.links.new(image_node.outputs["Alpha"], alpha)
            if alpha.links:
                try:
                    mat.surface_render_method = "DITHERED"
                except (AttributeError, TypeError):
                    pass
    return True


def _wants_gltf_repair(mat) -> bool:
    """Would this material lose its look on the way into the file?"""
    if mat is None or mat.node_tree is None:
        return False
    if _wants_uv_rewire(mat.node_tree):
        return True
    if _principled_surface(mat):
        return False
    return (
        _pick_base_image(mat.node_tree) is not None
        or _find_base_color(mat.node_tree) is not None
    )


def _needs_uv_proxy(ob: bpy.types.Object) -> bool:
    """Cheap pre-filter: could this object's textures go missing on export?"""
    if any(_wants_gltf_repair(m) for m in ob.data.materials if m):
        return True
    return any(mod.type == "NODES" for mod in ob.modifiers)


def _uv_proxies(renderable_only: bool) -> tuple[list, list, list, list, list]:
    """Build export stand-ins for objects whose textures the exporter would drop."""
    objects: list = []
    meshes: list = []
    mats: list = []
    groups: list = []
    hidden: list = []
    cache: dict[tuple[str, str], Any] = {}

    scene = bpy.context.scene
    dg = bpy.context.evaluated_depsgraph_get()
    for ob in list(scene.objects):
        if ob.type != "MESH" or (renderable_only and ob.hide_render):
            continue
        if not _needs_uv_proxy(ob):
            continue
        ev = ob.evaluated_get(dg)
        try:
            me = bpy.data.meshes.new_from_object(
                ev, preserve_all_data_layers=True, depsgraph=dg
            )
        except RuntimeError:
            continue
        needed = any(_wants_gltf_repair(m) for m in me.materials if m)
        uv_name = _promote_uv_attribute(me) if needed else None
        if uv_name is None or not me.polygons:
            bpy.data.meshes.remove(me)
            continue

        for i, mat in enumerate(me.materials):
            if mat is None:
                continue
            key = (mat.name, uv_name)
            if key not in cache:
                copy = mat.copy()
                _rewire_uv(copy.node_tree, uv_name, groups)
                if not _principled_surface(copy):
                    _graft_gltf_surface(copy, uv_name)
                cache[key] = copy
                mats.append(copy)
            me.materials[i] = cache[key]

        proxy = bpy.data.objects.new(f"{ob.name}_uvfix", me)
        proxy.matrix_world = ob.matrix_world.copy()
        scene.collection.objects.link(proxy)
        meshes.append(me)
        objects.append(proxy)

        ob.hide_render = True
        hidden.append(ob)

    return objects, meshes, mats, groups, hidden


def _drop_uv_proxies(objects, meshes, mats, groups, hidden) -> None:
    """Undo _uv_proxies, leaving the scene byte-for-byte as it was."""
    for ob in hidden:
        ob.hide_render = False
    for ob in objects:
        bpy.data.objects.remove(ob, do_unlink=True)
    for me in meshes:
        if me.users == 0:
            bpy.data.meshes.remove(me)
    for mat in mats:
        if mat.users == 0:
            bpy.data.materials.remove(mat)
    for group in groups:
        if group.users == 0:
            bpy.data.node_groups.remove(group)


def export_blend(
    path: str | Path = "scene.blend",
    *,
    pack: bool = True,
) -> str:
    """Save the complete Blender scene natively without skipping anything.

    Preserves all geometry, procedural node graphs, modifiers, materials,
    lighting, cameras, collections, animations, and world settings.

    Args:
        path: Destination .blend file path (e.g. 'scene.blend').
        pack: If True, packs all external textures and resource files into the .blend.
    """
    path = Path(path).resolve()
    path.parent.mkdir(parents=True, exist_ok=True)
    if pack:
        try:
            bpy.ops.file.pack_all()
        except Exception:
            pass
    bpy.ops.wm.save_as_mainfile(filepath=str(path), check_existing=False)
    return str(path)


save_blend = export_blend


def export_glb(
    path: str | Path = "scene.glb",
    *,
    selection: bool = False,
    apply_modifiers: bool = True,
    renderable_only: bool = True,
    repair_uvs: bool = True,
) -> str:
    """Export the scene to GLB with the settings the pipeline expects."""
    path = Path(path).resolve()
    path.parent.mkdir(parents=True, exist_ok=True)
    proxies = _uv_proxies(renderable_only) if repair_uvs else None
    try:
        bpy.ops.export_scene.gltf(
            filepath=str(path),
            export_format="GLB",
            use_selection=selection,
            use_renderable=renderable_only,
            export_apply=apply_modifiers,
            export_lights=False,
            export_cameras=False,
            export_attributes=True,
        )
    finally:
        if proxies is not None:
            _drop_uv_proxies(*proxies)
    return str(path)


__all__ = ["export_blend", "save_blend", "export_glb"]
