"""
Facade materials.

The source file uses one shader graph for every facade, repeated 29 times with
different textures and different Mapping/Hue-Saturation values:

    Texture Coordinate.UV -> Mapping -> Image Texture (base colour)
                                     -> Image Texture (roughness)
                                     -> Image Texture (normal)
    base colour -> Hue Saturation Value -> Principled BSDF.Base Color
    roughness                           -> Principled BSDF.Roughness
    normal      -> Normal Map           -> Principled BSDF.Normal

``FacadeMaterial`` rebuilds exactly that, parameterised.  The 29 captured
configurations are in ``material_specs.MATERIAL_SPECS``.

Textures: the originals are packed 1K-4K photographs.  They are not committed
here (142 MB), but they are recoverable byte-for-byte from the source file::

    python -m blendkit unpack "Buildings Generator.blend" -o out/textures

``build()`` looks for each image in ``texture_dir`` by its original datablock
name -- which is exactly what ``unpack`` writes -- then falls back to a
procedural stand-in so the graph is complete and renders even without them:
grey for base colour, flat blue for normals, mid-grey for roughness.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import bpy

from .material_specs import MATERIAL_SPECS

#: Which Principled BSDF input each texture role drives.
ROLE_TARGETS = {
    "base_color": ("Base Color", True),      # True -> route via Hue/Saturation
    "roughness": ("Roughness", False),
    "metallic": ("Metallic", False),
    "opacity": ("Alpha", False),
}

#: Neutral fill colours for roles whose image is missing.
PLACEHOLDER_COLORS = {
    "base_color": (0.5, 0.5, 0.5, 1.0),
    "roughness": (0.5, 0.5, 0.5, 1.0),
    "normal": (0.5, 0.5, 1.0, 1.0),
    "metallic": (0.0, 0.0, 0.0, 1.0),
    "opacity": (1.0, 1.0, 1.0, 1.0),
    "ambient_occlusion": (1.0, 1.0, 1.0, 1.0),
    "height": (0.0, 0.0, 0.0, 1.0),
}

#: Colour spaces: only base colour is colour data, the rest are raw scalars.
NON_COLOR_ROLES = {"roughness", "normal", "metallic", "opacity", "height",
                   "ambient_occlusion", "specular"}


@dataclass
class FacadeMaterial:
    """
    A PBR facade material.

    ``textures`` maps a role ('base_color', 'roughness', 'normal', ...) to an image
    name or path.  Anything missing becomes a neutral placeholder, so a material
    always builds.
    """

    name: str
    textures: dict[str, str] = field(default_factory=dict)
    mapping_scale: tuple[float, float, float] = (1.0, 1.0, 1.0)
    mapping_location: tuple[float, float, float] = (0.0, 0.0, 0.0)
    mapping_rotation: tuple[float, float, float] = (0.0, 0.0, 0.0)
    hue: float = 0.5
    saturation: float = 1.0
    value: float = 1.0
    normal_strength: float = 1.0
    roughness: float = 0.5
    metallic: float = 0.0

    # ------------------------------------------------------------------ factories
    @classmethod
    def from_spec(cls, name: str, spec: dict | None = None) -> "FacadeMaterial":
        """Build from a captured spec (defaults to the one recorded for *name*)."""
        spec = spec if spec is not None else MATERIAL_SPECS.get(name, {})
        return cls(
            name=name,
            textures=dict(spec.get("textures") or {}),
            mapping_scale=tuple(spec.get("mapping_scale", (1.0, 1.0, 1.0))),
            mapping_location=tuple(spec.get("mapping_location", (0.0, 0.0, 0.0))),
            mapping_rotation=tuple(spec.get("mapping_rotation", (0.0, 0.0, 0.0))),
            hue=spec.get("hue", 0.5),
            saturation=spec.get("saturation", 1.0),
            value=spec.get("value", 1.0),
            normal_strength=spec.get("normal_strength", 1.0),
            roughness=spec.get("roughness", 0.5),
            metallic=spec.get("metallic", 0.0),
        )

    @classmethod
    def plain(cls, name: str, color=(0.6, 0.6, 0.6, 1.0),
              roughness: float = 0.6) -> "FacadeMaterial":
        """A texture-free material -- useful when you have no image assets."""
        m = cls(name=name, roughness=roughness)
        m._plain_color = color                    # consumed by build()
        return m

    # ------------------------------------------------------------------ building
    def build(self, *, texture_dir: str | None = None,
              reuse: bool = True) -> bpy.types.Material:
        """Create (or refresh) the material datablock and return it."""
        mat = bpy.data.materials.get(self.name)
        if mat is not None and reuse and mat.node_tree and \
                len(mat.node_tree.nodes) > 2:
            return mat
        if mat is None:
            mat = bpy.data.materials.new(self.name)
        if mat.node_tree is None and hasattr(mat, "use_nodes"):
            mat.use_nodes = True                  # deprecated from Blender 6.0

        tree = mat.node_tree
        tree.nodes.clear()
        nodes, links = tree.nodes, tree.links

        out = nodes.new("ShaderNodeOutputMaterial")
        out.location = (600, 0)
        bsdf = nodes.new("ShaderNodeBsdfPrincipled")
        bsdf.location = (280, 0)
        links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
        bsdf.inputs["Roughness"].default_value = self.roughness
        bsdf.inputs["Metallic"].default_value = self.metallic

        plain = getattr(self, "_plain_color", None)
        if plain is not None and not self.textures:
            bsdf.inputs["Base Color"].default_value = plain
            return mat

        coord = nodes.new("ShaderNodeTexCoord")
        coord.location = (-900, 0)
        mapping = nodes.new("ShaderNodeMapping")
        mapping.location = (-720, 0)
        links.new(coord.outputs["UV"], mapping.inputs["Vector"])
        mapping.inputs["Location"].default_value = self.mapping_location
        mapping.inputs["Rotation"].default_value = self.mapping_rotation
        mapping.inputs["Scale"].default_value = self.mapping_scale

        y = 300
        for role, image_name in self.textures.items():
            tex = nodes.new("ShaderNodeTexImage")
            tex.name = f"tex_{role}"
            tex.label = role
            tex.location = (-480, y)
            y -= 300
            tex.image = self._image(image_name, role, texture_dir)
            tex.interpolation = "Linear"
            tex.extension = "REPEAT"
            tex.projection = "FLAT"
            links.new(mapping.outputs["Vector"], tex.inputs["Vector"])

            if role == "normal":
                nm = nodes.new("ShaderNodeNormalMap")
                nm.location = (-180, y + 300)
                nm.inputs["Strength"].default_value = self.normal_strength
                links.new(tex.outputs["Color"], nm.inputs["Color"])
                links.new(nm.outputs["Normal"], bsdf.inputs["Normal"])
                continue

            target, via_hsv = ROLE_TARGETS.get(role, (None, False))
            if target is None:
                continue                          # captured but unused, as in the original
            if via_hsv:
                hsv = nodes.new("ShaderNodeHueSaturation")
                hsv.location = (-180, y + 300)
                hsv.inputs["Hue"].default_value = self.hue
                hsv.inputs["Saturation"].default_value = self.saturation
                hsv.inputs["Value"].default_value = self.value
                links.new(tex.outputs["Color"], hsv.inputs["Color"])
                links.new(hsv.outputs["Color"], bsdf.inputs[target])
            else:
                links.new(tex.outputs["Color"], bsdf.inputs[target])

        return mat

    # ------------------------------------------------------------------ internals
    def _image(self, image_name: str, role: str,
               texture_dir: str | None) -> bpy.types.Image:
        """Find or fabricate the image datablock for one texture slot."""
        import os

        existing = bpy.data.images.get(image_name)
        if existing is not None and existing.size[0] and existing.has_data:
            return existing

        if texture_dir:
            for cand in (os.path.join(texture_dir, image_name),
                         os.path.join(texture_dir, os.path.basename(image_name))):
                if os.path.isfile(cand):
                    img = bpy.data.images.load(cand, check_existing=True)
                    img.name = image_name
                    self._tag_colorspace(img, role)
                    return img
        if os.path.isfile(image_name):
            img = bpy.data.images.load(image_name, check_existing=True)
            self._tag_colorspace(img, role)
            return img

        img = existing or bpy.data.images.new(image_name, 32, 32, alpha=False)
        img.generated_color = PLACEHOLDER_COLORS.get(role, (0.5, 0.5, 0.5, 1.0))
        self._tag_colorspace(img, role)
        return img

    @staticmethod
    def _tag_colorspace(img: bpy.types.Image, role: str) -> None:
        try:
            img.colorspace_settings.name = (
                "Non-Color" if role in NON_COLOR_ROLES else "sRGB")
        except Exception:
            pass                                   # colour-management config varies


def build_all(*, texture_dir: str | None = None,
              names: list[str] | None = None) -> dict[str, bpy.types.Material]:
    """Build every captured facade material (or just *names*)."""
    wanted = names if names is not None else sorted(MATERIAL_SPECS)
    return {n: FacadeMaterial.from_spec(n).build(texture_dir=texture_dir)
            for n in wanted}


def ensure(name: str, *, texture_dir: str | None = None) -> bpy.types.Material:
    """
    Get material *name*, building it from its captured spec if needed.

    Falls back to a plain grey material for names with no recorded spec, so a
    preset always ends up with something in its material slot.
    """
    mat = bpy.data.materials.get(name)
    if mat is not None:
        return mat
    if name in MATERIAL_SPECS:
        return FacadeMaterial.from_spec(name).build(texture_dir=texture_dir)
    return FacadeMaterial.plain(name).build(texture_dir=texture_dir)
