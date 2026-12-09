"""The named-lighting table: sun angles, sky colour, exposure. No shaders, no ``bpy``.

Split from :func:`shape_tools.scene.light` for the same reason
:mod:`shape_tools.surfaces` is split from :mod:`shape_tools.materials`: the agent
process has to be able to list what lighting exists and put it in a prompt, and it
must not import Blender to do so.

Three things about lighting here that are worth knowing before tuning any number:

* **A scene is lit by exactly two things**: one SUN and a flat-colour world. There
  is no HDRI in this tree, so the world *is* the ambient - which means the sky
  colour is what fills the shadow side, and a dark sky gives you black shadows.
* **The sun-to-sky ratio is what makes shadows exist.** This is the one that will
  waste your afternoon. A flat-colour world lights every surface from every
  direction at once, so its irradiance is roughly ``pi * mean(sky_color) *
  sky_strength`` - compare *that* against ``sun_energy``, not against
  ``sky_strength`` alone. Below about 4:1 the shadows visibly wash out; at 2:1
  they are gone and the render looks like it has no sun at all, whatever the
  numbers say. Every ``sky_strength`` below is derived from that ratio.
* **Exposure is a real lever.** ``scene.view_settings.exposure`` is in stops, and
  the night presets need it: the alternative is raising the sun until the shadows
  stop reading as night.
* **None of this survives glTF.** ``scene.export_glb`` passes
  ``export_lights=False``, so lighting is for the render, and a viewer opening
  ``scene.glb`` supplies its own. Judge lighting on the preview, not the export.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from typing import Any

RGB = tuple[float, float, float]


@dataclass(frozen=True)
class LightingSpec:
    """One named lighting setup: a sun, a sky, and an exposure.

    Angles are degrees. ``elevation`` is measured up from the horizon, so 90 is
    directly overhead and 0 is a sun sitting on the horizon; ``azimuth`` rotates
    it around the vertical axis. The preview camera looks from +X/-Y, so a
    negative azimuth puts the sun over the viewer's left shoulder and a positive
    one lights the scene from behind it.
    """

    key: str
    summary: str
    #: Irradiance in W/m2. Blender's own default is 1.0; direct daylight reads at
    #: 3-5 under the AgX/Filmic view transform this pipeline renders with.
    sun_energy: float = 4.0
    sun_color: RGB = (1.0, 1.0, 1.0)
    #: Angular diameter of the sun disc, degrees. This is the shadow-softness
    #: knob and nothing else: 0.53 is the real sun and gives razor edges, 30+
    #: reads as a bright overcast sky.
    sun_angle: float = 0.53
    elevation: float = 50.0
    azimuth: float = -40.0
    #: The world background. With no HDRI this is the entire ambient term, so it
    #: is what the shadow side of every object is lit by.
    sky_color: RGB = (0.55, 0.62, 0.72)
    #: Multiplier on ``sky_color``. Ambient irradiance is about
    #: ``pi * mean(sky_color) * sky_strength``; keep that well under
    #: ``sun_energy`` or the sun stops casting a visible shadow. 1.0 is already
    #: too much for a sunlit preset - the daylight setups here sit near 0.3.
    sky_strength: float = 0.3
    #: A second, much weaker sun from roughly opposite the first, at a low
    #: elevation. 0 disables it. Use it when a low or warm key leaves the shadow
    #: side dead - it is cheaper and more controllable than lifting the sky.
    fill_energy: float = 0.0
    fill_color: RGB = (0.55, 0.68, 1.0)
    #: Stops of exposure applied to the whole render. The honest way to make a
    #: night scene bright enough to read without pretending the sun is up.
    exposure: float = 0.0


LIGHTING: dict[str, LightingSpec] = {
    # sky_strength on each of these is pi * mean(sky_color) * strength measured
    # against sun_energy - the ratio in the comment - and then checked against a
    # render of the stand-in. Do not raise one without looking at the frame again.
    "noon": LightingSpec(
        key="noon",
        summary="High overhead sun, hard shadows, bright blue sky. Harsh and neutral.",
        sun_energy=5.0, sun_color=(1.0, 0.98, 0.95), sun_angle=0.53,
        elevation=78.0, azimuth=-35.0,
        sky_color=(0.42, 0.55, 0.78), sky_strength=0.30,   # ~9:1
    ),
    "afternoon": LightingSpec(
        key="afternoon",
        summary="Mid-afternoon sun, slightly warm, shadows long enough to read form.",
        sun_energy=4.0, sun_color=(1.0, 0.93, 0.82), sun_angle=0.8,
        elevation=38.0, azimuth=-55.0,
        sky_color=(0.48, 0.58, 0.75), sky_strength=0.30,   # ~7:1
    ),
    "golden_hour": LightingSpec(
        key="golden_hour",
        summary="Low orange sun, very long shadows, warm sky. The postcard light.",
        sun_energy=3.2, sun_color=(1.0, 0.72, 0.42), sun_angle=1.2,
        elevation=7.0, azimuth=-72.0,
        sky_color=(0.52, 0.44, 0.42), sky_strength=0.30,   # ~7:1
        fill_energy=0.35, fill_color=(0.45, 0.60, 1.0),
    ),
    "overcast": LightingSpec(
        key="overcast",
        summary="Flat white sky, no shadow direction. Safest light for judging colour.",
        sun_energy=1.2, sun_color=(0.95, 0.96, 1.0), sun_angle=35.0,
        elevation=60.0, azimuth=-30.0,
        sky_color=(0.62, 0.65, 0.70), sky_strength=0.48,   # ~1.2:1, deliberately flat
    ),
    "stormy": LightingSpec(
        key="stormy",
        summary="Dark grey sky, weak cool sun. Dramatic; everything reads desaturated.",
        # sun_angle stays narrow-ish and exposure stays at 0 on purpose. At angle 25
        # the penumbra swallows the shadow whole and this renders as `overcast`;
        # at +0.4 stops the darkness that makes it stormy is lifted straight back out.
        sun_energy=1.6, sun_color=(0.85, 0.88, 0.95), sun_angle=8.0,
        elevation=45.0, azimuth=-20.0,
        sky_color=(0.20, 0.22, 0.26), sky_strength=0.42,   # ~5:1
    ),
    "blue_hour": LightingSpec(
        key="blue_hour",
        summary="Just after sunset: no real sun, deep blue ambient, warm windows read.",
        sun_energy=0.35, sun_color=(0.60, 0.70, 1.0), sun_angle=10.0,
        elevation=4.0, azimuth=-85.0,
        sky_color=(0.09, 0.14, 0.28), sky_strength=0.56,   # ~1:1, ambient by design
        exposure=0.6,
    ),
    "night": LightingSpec(
        key="night",
        summary="Moonlight: cool, dim, still directional. Lit windows carry the scene.",
        # exposure 0, not the +0.7 this started at: lifting a night scene by two
        # thirds of a stop renders it as blue daylight and demotes the emissive
        # windows from "the brightest thing in frame" to "one more pale surface".
        # If a scene comes back too dark to judge, raise the windows, not this.
        sun_energy=0.5, sun_color=(0.62, 0.72, 1.0), sun_angle=3.0,
        elevation=55.0, azimuth=40.0,
        sky_color=(0.018, 0.028, 0.055), sky_strength=0.90,  # ~5:1 on a very dark sky
    ),
    "studio": LightingSpec(
        key="studio",
        summary="Neutral key plus fill on a grey surround. For asset shots, not scenes.",
        sun_energy=3.0, sun_color=(1.0, 1.0, 1.0), sun_angle=12.0,
        elevation=45.0, azimuth=-45.0,
        sky_color=(0.50, 0.50, 0.50), sky_strength=0.51,   # ~4:1
        fill_energy=1.0, fill_color=(1.0, 1.0, 1.0),
    ),
    "golden_classroom": LightingSpec(
        key="golden_classroom",
        summary="Warm low-angle late-afternoon sun streaming through classroom windows with cool sky fill.",
        sun_energy=4.2, sun_color=(1.0, 0.76, 0.48), sun_angle=1.5,
        elevation=11.0, azimuth=-78.0,
        sky_color=(0.55, 0.65, 0.80), sky_strength=0.22,
        fill_energy=0.45, fill_color=(0.55, 0.70, 0.95),
    ),
    "orbital": LightingSpec(
        key="orbital",
        summary="Harsh unfiltered orbital sunlight on a black space sky with cool Earthshine fill.",
        sun_energy=5.5, sun_color=(1.0, 0.99, 0.97), sun_angle=0.53,
        elevation=14.0, azimuth=-60.0,
        sky_color=(0.008, 0.012, 0.025), sky_strength=0.12,
        fill_energy=0.45, fill_color=(0.35, 0.62, 1.0),
    ),
}

#: Fields a caller may override, in the order they are worth thinking about.
TUNABLE: tuple[str, ...] = (
    "sun_energy", "sun_color", "sun_angle", "elevation", "azimuth",
    "sky_color", "sky_strength", "fill_energy", "fill_color", "exposure",
)

#: Overrides that must be a 3-component colour, so a bare number is caught here
#: rather than raising inside Blender halfway through a render.
_COLOURS = frozenset({"sun_color", "sky_color", "fill_color"})


def presets() -> list[str]:
    """Every lighting name :func:`shape_tools.scene.light` accepts."""
    return list(LIGHTING)


def resolve(preset: str = "noon", **overrides: Any) -> LightingSpec:
    """The named spec with ``overrides`` applied, validated.

    Raises:
        KeyError: unknown preset name.
        TypeError: an override that is not tunable, or a colour given as a scalar.
    """
    if preset not in LIGHTING:
        raise KeyError(
            f"unknown lighting {preset!r}. Known: {', '.join(LIGHTING)}"
        )
    if not overrides:
        return LIGHTING[preset]

    unknown = set(overrides) - set(TUNABLE)
    if unknown:
        raise TypeError(
            f"cannot override {', '.join(sorted(unknown))}. "
            f"Tunable: {', '.join(TUNABLE)}"
        )

    clean: dict[str, Any] = {}
    for name, value in overrides.items():
        if name in _COLOURS:
            if isinstance(value, (int, float)) or len(tuple(value)) < 3:
                raise TypeError(
                    f"{name} is an (r, g, b) triple in linear 0-1, not {value!r}."
                )
            clean[name] = tuple(float(c) for c in tuple(value)[:3])
        else:
            clean[name] = float(value)
    return replace(LIGHTING[preset], **clean)


def describe_lighting() -> str:
    """The lighting table as text, for a prompt or a tool docstring."""
    lines = []
    for spec in LIGHTING.values():
        flags = []
        if spec.sun_angle >= 15.0:
            flags.append("soft shadows")
        if spec.fill_energy:
            flags.append("has fill")
        if spec.exposure:
            flags.append(f"+{spec.exposure:g} stops")
        note = f"  [{', '.join(flags)}]" if flags else ""
        lines.append(f"{spec.key:14s} {spec.summary}{note}")
    return "\n".join(lines)


def describe_light(key: str) -> str:
    """One setup's current values, so a tweak starts from what is really there."""
    spec = LIGHTING[key]
    lines = [f"{spec.key}: {spec.summary}", ""]
    for name in TUNABLE:
        value = getattr(spec, name)
        if isinstance(value, tuple):
            value = "(" + ", ".join(f"{v:.3f}" for v in value) + ")"
        lines.append(f"  {name:14s} {value}")
    return "\n".join(lines)


def light_expr(preset: str, overrides: dict[str, Any]) -> str:
    """The ``st.light(...)`` call that reproduces this setup."""
    args = [f"{preset!r}"] + [f"{key}={value!r}" for key, value in overrides.items()]
    return f"st.light({', '.join(args)})"


__all__ = [
    "RGB", "LightingSpec", "LIGHTING", "TUNABLE",
    "presets", "resolve", "describe_lighting", "describe_light", "light_expr",
]
