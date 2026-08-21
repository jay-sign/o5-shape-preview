"""A general material library, harvested from what the generators already ship.

Named surfaces rather than shader graphs::

    stone  = material("stone")
    grass  = material("grass", uv_scale=8.0)
    glass  = material("window_glass", tint=(0.75, 0.85, 0.9, 1.0))
    apply_material(wall, material("plaster", base_color=(0.86, 0.82, 0.74, 1.0)))

Two things shape the design:

* **Reuse over reinvention.** The textured surfaces are built by
  ``buildings.materials.FacadeMaterial``, which is the source file's own
  UV -> Mapping -> Image -> HSV -> Principled graph with normal-map branch, and
  already handles absolute paths, colour-space tagging and neutral placeholders
  for missing images. Facades go straight through ``buildings.materials.ensure``.
* **glTF is the deliverable.** ``scene.glb`` cannot carry procedural node
  graphs, so :func:`material` defaults to ``glb_safe=True``: Principled scalars
  plus real image textures only. Passing ``glb_safe=False`` adds the noise-driven
  variation that makes a Cycles/EEVEE render better and a GLB no different.

Real 4K PBR textures exist on disk for rock and grass (shipped with the Terrain
Generator) and for 29 building facades. Everything else is authored scalars,
which is honest: a flat, correctly-valued Principled surface reads far better
than a procedural graph that silently flattens to grey on export.

The surface *table* lives in :mod:`shape_tools.surfaces`, which imports no bpy,
so an agent can list and validate surfaces without starting Blender. Everything
it exports is re-exported here.
"""

from __future__ import annotations

from collections.abc import Iterable
from pathlib import Path
from typing import Any

import bpy

from . import registry
from .registry import BUILDING_TEXTURES, TERRAIN_ASSETS
from .surfaces import (
    LEAF_TEXTURES,
    RGBA,
    SURFACES,
    TUNABLE,
    SurfaceSpec,
    describe_surface,
    describe_surfaces,
    surfaces,
)


# ---------------------------------------------------------------------------
# building
# ---------------------------------------------------------------------------


def _facade_material_class():
    """``buildings.materials.FacadeMaterial`` - the source file's own PBR graph."""
    return registry.load("building").materials


def _unlink(tree: Any, bsdf: Any, socket: str) -> tuple[Any, Any] | None:
    """Detach whatever drives ``bsdf.inputs[socket]`` and return it.

    Returns ``(node, out_socket)`` so the caller can re-insert something in the
    middle of that connection, or ``None`` when the socket is a plain literal.
    """
    for link in list(tree.links):
        if link.to_node.name == bsdf.name and link.to_socket.name == socket:
            source = (link.from_node, link.from_socket)
            tree.links.remove(link)
            return source
    return None


def _override_roughness(tree: Any, bsdf: Any, value: float) -> None:
    """Make a requested roughness real even when a roughness *map* is wired in.

    Blender ignores ``default_value`` on a linked socket, so on the textured
    surfaces (stone, stone_grey, grass) writing the number changed nothing while
    still reading back as the number you wrote - a knob that silently did nothing
    and then lied about it. Instead the map is remapped into a narrow band centred
    on the requested value, so ``roughness=0.08`` means "average 0.08" and the
    photograph's relative variation survives.
    """
    source = _unlink(tree, bsdf, "Roughness")
    if source is None:
        bsdf.inputs["Roughness"].default_value = value
        return
    node, out = source
    width = min(0.15, max(value, 0.0), max(1.0 - value, 0.0))
    remap = tree.nodes.new("ShaderNodeMapRange")
    remap.name = remap.label = "roughness_override"
    remap.location = (node.location.x + 160, node.location.y - 140)
    remap.clamp = True
    for socket, amount in (("From Min", 0.0), ("From Max", 1.0),
                           ("To Min", value - width), ("To Max", value + width)):
        remap.inputs[socket].default_value = min(1.0, max(0.0, amount))
    tree.links.new(out, remap.inputs["Value"])
    tree.links.new(remap.outputs["Result"], bsdf.inputs["Roughness"])


def _override_base_color(tree: Any, bsdf: Any, colour: RGBA) -> None:
    """Tint a photographic albedo by the requested colour rather than replacing it.

    Replacing it would throw the photograph away, which is the whole reason for
    picking a textured base; multiplying keeps the stone and recolours it.
    """
    source = _unlink(tree, bsdf, "Base Color")
    if source is None:
        bsdf.inputs["Base Color"].default_value = colour
        return
    node, out = source
    mix = tree.nodes.new("ShaderNodeMix")
    mix.data_type = "RGBA"
    mix.blend_type = "MULTIPLY"
    mix.name = mix.label = "base_color_override"
    mix.location = (node.location.x + 160, node.location.y + 140)
    # ShaderNodeMix carries one socket per data type under the same name, so these
    # are matched by (name, type) rather than looked up by name - see _build_principled.
    for socket in mix.inputs:
        if socket.name == "Factor" and socket.type == "VALUE":
            socket.default_value = 1.0
        elif socket.name == "B" and socket.type == "RGBA":
            socket.default_value = colour
    target = next(s for s in mix.inputs if s.name == "A" and s.type == "RGBA")
    result = next(s for s in mix.outputs if s.type == "RGBA")
    tree.links.new(out, target)
    tree.links.new(result, bsdf.inputs["Base Color"])


def _finish(material: bpy.types.Material, spec: SurfaceSpec) -> bpy.types.Material:
    """Datablock-level flags, which are independent of how the graph was built."""
    if spec.blend != "OPAQUE":
        for attr, value in (("blend_method", spec.blend),
                            ("surface_render_method", "BLENDED"),
                            # Legacy EEVEE only refracts materials that opt in;
                            # EEVEE Next has no such flag and ignores this.
                            ("use_screen_refraction", True)):
            try:
                setattr(material, attr, value)
            except (AttributeError, TypeError):
                pass  # the attribute moved or was dropped between 4.x and 5.x
    material.use_backface_culling = spec.backface_culling
    return material


def _build_textured(
    spec: SurfaceSpec, name: str, *, requested: frozenset[str] = frozenset()
) -> bpy.types.Material:
    """Delegate to FacadeMaterial, which already does image PBR properly.

    ``requested`` names the fields the caller passed explicitly. Only those get
    the rewiring above: applying it unconditionally would re-centre every
    surface's stock roughness around its own default and change how the shipped
    materials look.
    """
    mats = _facade_material_class()
    facade = mats.FacadeMaterial(
        name=name,
        textures=dict(spec.textures),
        mapping_scale=(spec.uv_scale, spec.uv_scale, 1.0),
        roughness=spec.roughness,
        metallic=spec.metallic,
        normal_strength=spec.normal_strength,
        hue=spec.hue,
        saturation=spec.saturation,
        value=spec.value,
    )
    material = facade.build(texture_dir=str(TERRAIN_ASSETS), reuse=False)
    tree = material.node_tree
    bsdf = tree.nodes.get("Principled BSDF")
    if bsdf is None:
        bsdf = next((n for n in tree.nodes
                     if n.bl_idname == "ShaderNodeBsdfPrincipled"), None)
    if bsdf is None:
        return _finish(material, spec)

    if "roughness" in requested:
        _override_roughness(tree, bsdf, float(spec.roughness))
    if "base_color" in requested or "base_color" not in spec.textures:
        _override_base_color(tree, bsdf, spec.base_color)
    return _finish(material, spec)


def _build_principled(spec: SurfaceSpec, name: str, *, glb_safe: bool) -> bpy.types.Material:
    """Scalar Principled surface, plus optional noise break-up."""
    material = bpy.data.materials.new(name)
    if material.node_tree is None and hasattr(material, "use_nodes"):
        material.use_nodes = True

    tree = material.node_tree
    tree.nodes.clear()
    nodes, links = tree.nodes, tree.links

    output = nodes.new("ShaderNodeOutputMaterial")
    output.location = (500, 0)
    bsdf = nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.location = (200, 0)
    links.new(bsdf.outputs["BSDF"], output.inputs["Surface"])

    def put(socket: str, value: Any) -> None:
        if socket in bsdf.inputs:
            bsdf.inputs[socket].default_value = value

    put("Base Color", spec.base_color)
    put("Roughness", spec.roughness)
    put("Metallic", spec.metallic)
    put("IOR", spec.ior)
    put("Alpha", spec.alpha)
    # Renamed across versions: "Transmission Weight" in 4.x+, "Transmission" before.
    for candidate in ("Transmission Weight", "Transmission"):
        if candidate in bsdf.inputs:
            bsdf.inputs[candidate].default_value = spec.transmission
            break
    if spec.emission_strength:
        put("Emission Color", spec.emission_color)
        put("Emission Strength", spec.emission_strength)

    if spec.variation and not glb_safe:
        # Cheap plausible break-up: one noise texture mixing the base colour
        # toward a darker copy of itself. Deliberately skipped for glTF, where it
        # flattens to nothing and only the scalars above survive.
        #
        # `variation` is an amplitude, so it maps to the *mix factor ceiling*,
        # not to a ramp width. Driving a ColorRamp's element positions with it
        # inverts the meaning - a narrow ramp is a step function, so small values
        # came out as hard 45% blotches instead of a faint mottle.
        noise = nodes.new("ShaderNodeTexNoise")
        noise.location = (-520, 120)
        noise.inputs["Scale"].default_value = spec.variation_scale
        noise.inputs["Detail"].default_value = 6.0

        amount = nodes.new("ShaderNodeMapRange")
        amount.location = (-300, 120)
        amount.inputs["From Min"].default_value = 0.35
        amount.inputs["From Max"].default_value = 0.65
        amount.inputs["To Min"].default_value = 0.0
        amount.inputs["To Max"].default_value = min(1.0, spec.variation * 2.0)
        links.new(noise.outputs["Fac"], amount.inputs["Value"])

        mix = nodes.new("ShaderNodeMix")
        mix.data_type = "RGBA"
        mix.location = (-60, 60)
        dark = tuple(c * 0.5 for c in spec.base_color[:3]) + (spec.base_color[3],)
        # ShaderNodeMix carries one socket per data type under the same name, so
        # these have to be matched by (name, type) rather than looked up by name.
        for socket in mix.inputs:
            if socket.type != "RGBA":
                continue
            if socket.name == "A":
                socket.default_value = spec.base_color
            elif socket.name == "B":
                socket.default_value = dark
        links.new(amount.outputs["Result"], mix.inputs["Factor"])
        for socket in mix.outputs:
            if socket.type == "RGBA":
                links.new(socket, bsdf.inputs["Base Color"])
                break

    return _finish(material, spec)


# ---------------------------------------------------------------------------
# what a given override actually does
# ---------------------------------------------------------------------------

# Fields only the photographic graph wires up, and fields only the scalar
# Principled graph wires up. Anything asked for on the wrong side of this split
# is accepted, stored on the spec, and then quietly ignored by the builder - so
# it is reported rather than silently dropped.
_TEXTURED_ONLY = frozenset({"hue", "saturation", "value", "uv_scale"})
_SCALAR_ONLY = frozenset({
    "ior", "alpha", "transmission", "emission_color", "emission_strength",
    "variation", "variation_scale",
})


def inert_overrides(
    kind: str, names: Iterable[str], *, glb_safe: bool = True
) -> dict[str, str]:
    """Which of ``names`` will have no visible effect on ``kind``, and why.

    The two builders wire up different subsets of :class:`SurfaceSpec`, and
    :func:`material` accepts every field for either - so ``saturation`` on
    ``wood`` or ``transmission`` on ``stone`` is taken without complaint and then
    ignored. This is what lets a caller be told that instead of discovering it in
    a render that never changed.
    """
    spec = SURFACES.get(kind)
    if spec is None:
        return {}
    textured = bool(spec.textures)
    dead: dict[str, str] = {}
    for name in names:
        if name == "tint":
            name = "base_color"
        if textured and name in _SCALAR_ONLY:
            dead[name] = (
                f"{kind!r} is a photographic surface and its graph does not wire "
                f"{name} at all. Only a scalar surface has it."
            )
        elif not textured and name in _TEXTURED_ONLY:
            dead[name] = (
                f"{kind!r} has no texture, so there is no photo to {name} and no "
                f"UV mapping node to scale. Change base_color directly instead."
            )
        elif name == "normal_strength" and "normal" not in spec.textures:
            dead[name] = (
                f"{kind!r} has no normal map, so there is no normal to strengthen. "
                f"Surface relief has to come from the geometry."
            )
        elif name in ("variation", "variation_scale") and glb_safe and not textured:
            dead[name] = (
                "procedural variation is skipped while glb_safe is True, because "
                "glTF cannot carry it."
            )
    return dead


# ---------------------------------------------------------------------------
# public API
# ---------------------------------------------------------------------------


def material(
    kind: str,
    *,
    name: str | None = None,
    glb_safe: bool = True,
    reuse: bool = True,
    **overrides: Any,
) -> bpy.types.Material:
    """Build a named surface material.

    Args:
        kind: One of :data:`SURFACES` - ``stone, stone_grey, grass, dirt, sand,
            snow, bark, bark_birch, leaf, leaf_autumn, plaster, concrete, brick,
            roof_tile, roof_slate, wood, metal, metal_rusted, copper_patina,
            asphalt, water, window_glass, window_lit``.
        name: Datablock name. Defaults to a name derived from ``kind`` and the
            overrides, so two different tweaks of ``stone`` do not collide.
        glb_safe: Keep to Principled scalars and image textures, which is all
            glTF can carry. ``False`` adds procedural variation for renders.
        reuse: Return an existing datablock of the same name instead of rebuilding.
        **overrides: Any :class:`SurfaceSpec` field - ``base_color``,
            ``roughness``, ``metallic``, ``uv_scale``, ``emission_strength``, ...
            ``tint`` is accepted as an alias for ``base_color``.

    Returns:
        The material datablock.
    """
    if kind not in SURFACES:
        import difflib

        near = difflib.get_close_matches(kind, SURFACES, n=3, cutoff=0.4)
        raise KeyError(
            f"unknown surface {kind!r}."
            + (f" Did you mean {' or '.join(near)}?" if near else "")
            + f" Known: {', '.join(SURFACES)}"
        )

    if "tint" in overrides:
        overrides["base_color"] = overrides.pop("tint")

    base = SURFACES[kind]
    valid = set(base.__dataclass_fields__)
    unknown = set(overrides) - valid
    if unknown:
        raise TypeError(
            f"material({kind!r}) got unknown override(s) {', '.join(sorted(unknown))}. "
            f"Valid: {', '.join(sorted(valid - {'key', 'summary'}))}"
        )

    spec = SurfaceSpec(**{**base.__dict__, **overrides})
    spec.textures = dict(spec.textures)  # never share the table's dict
    if name is None:
        suffix = "" if not overrides else "_" + "_".join(sorted(overrides))
        name = f"{kind}{suffix}"

    existing = bpy.data.materials.get(name)
    if existing is not None and reuse:
        return existing

    if spec.textures:
        return _build_textured(spec, name, requested=frozenset(overrides))
    return _build_principled(spec, name, glb_safe=glb_safe)


def apply_material(
    obj: bpy.types.Object,
    mat: bpy.types.Material | str,
    *,
    slot: int = 0,
    replace: bool = True,
    link: str = "DATA",
) -> bpy.types.Material:
    """Put ``mat`` in ``obj``'s material slot ``slot``, creating slots as needed.

    Accepts a surface name as a shortcut: ``apply_material(wall, "plaster")``.

    Args:
        link: ``"DATA"`` writes to the *mesh* datablock, which is what you almost
            always want - but every object sharing that mesh changes with it.
            ``"OBJECT"`` binds the material to this object alone, which is the
            one you need for anything from :func:`shape_tools.generators.instance`
            or any other copy that deliberately shares its geometry.
    """
    if isinstance(mat, str):
        mat = material(mat) if mat in SURFACES else bpy.data.materials[mat]

    data = obj.data
    if data is None or not hasattr(data, "materials"):
        raise TypeError(f"{obj.name!r} ({obj.type}) has no material slots.")

    if link.upper() == "OBJECT":
        # Slot *count* still comes from the mesh, so the mesh needs the slot to
        # exist; only the assignment is per-object.
        while len(data.materials) <= slot:
            data.materials.append(None)
        obj.material_slots[slot].link = "OBJECT"
        obj.material_slots[slot].material = mat
        return mat

    if replace and slot < len(data.materials):
        data.materials[slot] = mat
        return mat
    while len(data.materials) < slot:
        data.materials.append(None)
    data.materials.append(mat)
    return mat


def facade(name: str = "w6", *, texture_dir: str | Path | None = None) -> bpy.types.Material:
    """One of the 29 recovered building facade materials (``w2``-``w28``, ``window1``).

    These are photographic: a single panel image already depicts 15-20 storeys of
    windows, which is why a 4-'floor' building reads as a high-rise.
    """
    mats = _facade_material_class()
    directory = str(texture_dir) if texture_dir else (
        str(BUILDING_TEXTURES) if BUILDING_TEXTURES.is_dir() else None
    )
    return mats.ensure(name, texture_dir=directory)


def facade_names() -> list[str]:
    """The facade material names that have a captured spec."""
    return sorted(registry.load("building").MATERIAL_SPECS)


def terrain_material(
    *,
    name: str = "Terrain Material",
    asset_dir: str | Path | None = None,
    replace: bool = True,
    **overrides: Any,
) -> bpy.types.Material:
    """The Terrain Generator's slope-blended rock/grass shader.

    Chooses rock vs grass by surface slope in the shader rather than by a mask
    you paint, and uses displacement - so it needs Cycles to look right and does
    not survive glTF export. ``overrides`` are ``TerrainMaterialConfig`` fields
    (``rock_strength``, ``rock_scale``, ``grass_scale``, ``rock_color``,
    ``grass_color``, ``grass_covered``).
    """
    tg = registry.load("terrain")
    textures = tg.TerrainTexturePaths.from_directory(asset_dir or TERRAIN_ASSETS)
    return tg.create_terrain_material(
        textures, tg.TerrainMaterialConfig(**overrides), name, replace=replace
    )


def cloud_material(name: str = "Cloud Volume") -> bpy.types.Material:
    """The Cloud Generator's principled-volume material. Volumes do not export to glTF."""
    return registry.load("cloud").ensure_cloud_material(name)


def leaf_texture_material(
    index: int = 3,
    *,
    name: str | None = None,
    base_color: RGBA | None = None,
) -> bpy.types.Material:
    """Alpha-cut foliage using one of the 12 packaged stgtree leaf textures.

    Unlike :func:`material` with ``'leaf'``, this has real leaf shapes, so a flat
    card reads as foliage. Survives glTF export because it is an image texture.
    """
    path = LEAF_TEXTURES / f"leavesTexture{index:02d}.png"
    if not path.is_file():
        raise FileNotFoundError(f"no leaf texture {index} at {path}")

    mat = bpy.data.materials.new(name or f"leaf_texture_{index:02d}")
    if mat.node_tree is None and hasattr(mat, "use_nodes"):
        mat.use_nodes = True
    tree = mat.node_tree
    tree.nodes.clear()
    nodes, links = tree.nodes, tree.links

    output = nodes.new("ShaderNodeOutputMaterial")
    output.location = (500, 0)
    bsdf = nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.location = (200, 0)
    links.new(bsdf.outputs["BSDF"], output.inputs["Surface"])
    bsdf.inputs["Roughness"].default_value = 0.55

    tex = nodes.new("ShaderNodeTexImage")
    tex.location = (-200, 0)
    tex.image = bpy.data.images.load(str(path), check_existing=True)
    links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])
    links.new(tex.outputs["Alpha"], bsdf.inputs["Alpha"])
    if base_color is not None:
        bsdf.inputs["Base Color"].default_value = base_color

    for attr, value in (("blend_method", "CLIP"), ("surface_render_method", "DITHERED")):
        try:
            setattr(mat, attr, value)
        except (AttributeError, TypeError):
            pass
    mat.use_backface_culling = False
    return mat


__all__ = [
    # re-exported from .surfaces, so `materials` stays the one name callers need
    "RGBA", "SurfaceSpec", "SURFACES", "TUNABLE", "LEAF_TEXTURES",
    "surfaces", "describe_surfaces", "describe_surface",
    # built here
    "material", "apply_material", "facade", "facade_names", "inert_overrides",
    "terrain_material", "cloud_material", "leaf_texture_material",
]
