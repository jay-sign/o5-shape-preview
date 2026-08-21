"""The named-surface table: numbers and texture paths, no shaders.

Split out of :mod:`shape_tools.materials` for one reason: the agent process has
to be able to *read* this - to list what surfaces exist, put their summaries in a
prompt, and validate a name before spending a Blender subprocess on it - and
``materials`` imports ``bpy``. The data has no need of Blender, so it lives here
and ``materials`` imports it back.

If you are adding a surface, add it here. :mod:`shape_tools.materials` turns any
entry into a real material without further changes.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from . import registry

RGBA = tuple[float, float, float, float]

#: The stgtree leaf artwork, usable as a real alpha-cut foliage texture.
LEAF_TEXTURES = registry.LEAF_TEXTURES


@dataclass
class SurfaceSpec:
    """One named surface. Scalars are the glTF-safe part; everything else is extra."""

    key: str
    summary: str
    base_color: RGBA = (0.5, 0.5, 0.5, 1.0)
    roughness: float = 0.6
    metallic: float = 0.0
    ior: float = 1.45
    alpha: float = 1.0
    transmission: float = 0.0
    emission_color: RGBA = (0.0, 0.0, 0.0, 1.0)
    emission_strength: float = 0.0
    #: role -> absolute image path. Roles: base_color, roughness, normal, metallic, opacity.
    textures: dict[str, str] = field(default_factory=dict)
    uv_scale: float = 1.0
    normal_strength: float = 1.0
    #: Hue/saturation/value applied to the sampled albedo. Textured surfaces only -
    #: this is how you recolour a photograph (saturation=0.2 greys a brown rock).
    hue: float = 0.5
    saturation: float = 1.0
    value: float = 1.0
    #: Noise-driven colour/roughness break-up, skipped when glb_safe=True.
    variation: float = 0.0
    variation_scale: float = 4.0
    backface_culling: bool = False
    blend: str = "OPAQUE"


def _terrain(name: str) -> str:
    return str(registry.TERRAIN_ASSETS / name)


SURFACES: dict[str, SurfaceSpec] = {
    "stone": SurfaceSpec(
        key="stone",
        summary="Warm brown lichen-flecked sandstone, real 2K albedo/roughness photos.",
        base_color=(0.30, 0.22, 0.16, 1.0),
        roughness=0.82,
        textures={
            "base_color": _terrain("rock_face_03_diff.png"),
            "roughness": _terrain("rock_face_03_rough.png"),
        },
        uv_scale=2.0,
        variation=0.12,
    ),
    "stone_grey": SurfaceSpec(
        key="stone_grey",
        summary="The same rock photo desaturated to cool grey - granite, kerbs, walls.",
        base_color=(0.30, 0.30, 0.30, 1.0),
        roughness=0.80,
        textures={
            "base_color": _terrain("rock_face_03_diff.png"),
            "roughness": _terrain("rock_face_03_rough.png"),
        },
        uv_scale=2.0,
        saturation=0.15,
        value=0.85,
    ),
    "grass": SurfaceSpec(
        key="grass",
        summary="Ground-cover grass, real 2K albedo/roughness/normal photos.",
        base_color=(0.13, 0.24, 0.07, 1.0),
        roughness=0.75,
        textures={
            "base_color": _terrain("grass_03_Albedo.jpg"),
            "roughness": _terrain("grass_03_Roughness.jpg"),
            "normal": _terrain("grass_03_Normal.jpg"),
        },
        uv_scale=12.0,
        value=1.25,  # the source photo is shot in shade and reads near-black lit
        variation=0.10,
    ),
    "dirt": SurfaceSpec(
        key="dirt", summary="Bare earth / packed soil path.",
        base_color=(0.16, 0.11, 0.07, 1.0), roughness=0.90, variation=0.18,
    ),
    "sand": SurfaceSpec(
        key="sand", summary="Dry sand, slightly warm and bright.",
        base_color=(0.62, 0.53, 0.36, 1.0), roughness=0.85, variation=0.08,
    ),
    "snow": SurfaceSpec(
        key="snow", summary="Fresh snow: very bright, slightly translucent-looking.",
        base_color=(0.90, 0.93, 0.97, 1.0), roughness=0.35, variation=0.05,
    ),
    "bark": SurfaceSpec(
        key="bark", summary="Dark brown tree bark. Matches the Albero fallback tone.",
        base_color=(0.10, 0.055, 0.030, 1.0), roughness=0.88, variation=0.20,
    ),
    "bark_birch": SurfaceSpec(
        key="bark_birch", summary="Pale birch bark with dark flecking.",
        base_color=(0.72, 0.70, 0.66, 1.0), roughness=0.72, variation=0.30,
    ),
    "leaf": SurfaceSpec(
        key="leaf",
        summary="Foliage. Backface culling off so single-sided leaf cards read from both sides.",
        base_color=(0.055, 0.20, 0.035, 1.0), roughness=0.55, variation=0.14,
    ),
    "leaf_autumn": SurfaceSpec(
        key="leaf_autumn", summary="Autumn foliage, amber to rust.",
        base_color=(0.42, 0.16, 0.035, 1.0), roughness=0.58, variation=0.25,
    ),
    "plaster": SurfaceSpec(
        key="plaster", summary="Painted render/stucco wall. The default European facade.",
        base_color=(0.82, 0.78, 0.70, 1.0), roughness=0.72, variation=0.06,
    ),
    "concrete": SurfaceSpec(
        key="concrete", summary="Poured concrete, cool grey.",
        base_color=(0.40, 0.40, 0.39, 1.0), roughness=0.68, variation=0.10,
    ),
    "brick": SurfaceSpec(
        key="brick", summary="Fired clay brick, red-brown.",
        base_color=(0.28, 0.11, 0.075, 1.0), roughness=0.80, variation=0.16,
    ),
    "roof_tile": SurfaceSpec(
        key="roof_tile", summary="Terracotta roof tile.",
        base_color=(0.34, 0.12, 0.065, 1.0), roughness=0.70, variation=0.12,
    ),
    "roof_slate": SurfaceSpec(
        key="roof_slate", summary="Dark grey slate roof, slightly glossy when wet.",
        base_color=(0.055, 0.058, 0.065, 1.0), roughness=0.45, variation=0.08,
    ),
    "wood": SurfaceSpec(
        key="wood", summary="Sawn timber - beams, planks, shutters.",
        base_color=(0.28, 0.16, 0.075, 1.0), roughness=0.65, variation=0.15,
    ),
    "metal": SurfaceSpec(
        key="metal", summary="Bare steel. Raise roughness for cast iron, lower for chrome.",
        base_color=(0.55, 0.56, 0.58, 1.0), roughness=0.35, metallic=1.0,
    ),
    "metal_rusted": SurfaceSpec(
        key="metal_rusted", summary="Corroded iron: mostly dielectric rust over metal.",
        base_color=(0.24, 0.10, 0.045, 1.0), roughness=0.85, metallic=0.25, variation=0.30,
    ),
    "copper_patina": SurfaceSpec(
        key="copper_patina", summary="Weathered copper roof, verdigris green.",
        base_color=(0.19, 0.42, 0.36, 1.0), roughness=0.60, metallic=0.35, variation=0.20,
    ),
    "asphalt": SurfaceSpec(
        key="asphalt", summary="Road surface, near-black and matte.",
        base_color=(0.055, 0.055, 0.060, 1.0), roughness=0.80, variation=0.08,
    ),
    "water": SurfaceSpec(
        key="water",
        summary="Still water. Transmissive - needs EEVEE/Cycles; GLB keeps only the tint.",
        base_color=(0.055, 0.13, 0.16, 1.0), roughness=0.05, ior=1.333,
        transmission=1.0, alpha=0.55, blend="BLEND",
    ),
    "window_glass": SurfaceSpec(
        key="window_glass",
        summary="Window glazing, slightly blue-green, faintly reflective.",
        base_color=(0.72, 0.80, 0.82, 1.0), roughness=0.05, ior=1.52,
        transmission=0.92, alpha=0.28, blend="BLEND", backface_culling=True,
    ),
    "window_lit": SurfaceSpec(
        key="window_lit", summary="A window with the light on - warm emission, for night scenes.",
        base_color=(0.05, 0.05, 0.05, 1.0), roughness=0.15,
        emission_color=(1.0, 0.82, 0.55, 1.0), emission_strength=3.0,
    ),
}

#: Fields a caller may override, in the order they are worth thinking about.
TUNABLE: tuple[str, ...] = (
    "base_color", "roughness", "metallic", "ior", "alpha", "transmission",
    "emission_color", "emission_strength", "uv_scale", "normal_strength",
    "hue", "saturation", "value", "variation", "variation_scale",
    "backface_culling", "blend",
)


def surfaces() -> list[str]:
    """Every surface name :func:`shape_tools.materials.material` accepts."""
    return list(SURFACES)


def describe_surfaces() -> str:
    """The surface table as text, for a prompt or a tool docstring."""
    lines = []
    for spec in SURFACES.values():
        flags = []
        if spec.textures:
            flags.append("real textures")
        if spec.transmission:
            flags.append("transmissive - EEVEE/Cycles only")
        if spec.emission_strength:
            flags.append("emissive")
        note = f"  [{', '.join(flags)}]" if flags else ""
        lines.append(f"{spec.key:16s} {spec.summary}{note}")
    return "\n".join(lines)


def describe_surface(key: str) -> str:
    """One surface's current values, so a tweak starts from what is really there."""
    spec = SURFACES[key]
    lines = [f"{spec.key}: {spec.summary}", ""]
    for name in TUNABLE:
        value = getattr(spec, name)
        if isinstance(value, tuple):
            value = "(" + ", ".join(f"{v:.3f}" for v in value) + ")"
        lines.append(f"  {name:18s} {value}")
    if spec.textures:
        lines.append("  textures:")
        lines += [f"    {role:12s} {Path(path).name}" for role, path in spec.textures.items()]
    return "\n".join(lines)


__all__ = [
    "RGBA", "SurfaceSpec", "SURFACES", "TUNABLE", "LEAF_TEXTURES",
    "surfaces", "describe_surfaces", "describe_surface",
]
