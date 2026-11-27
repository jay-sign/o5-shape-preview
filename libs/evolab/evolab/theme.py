"""Design tokens: one quiet, warm-paper palette shared by every renderer (PNG, GIF, charts, HTML).

Principles: the world is a floor plan (ink walls, paper field); agents are the only saturated things;
colour is spent on meaning, never decoration; type is small, tabular and muted.
"""
from __future__ import annotations

from typing import Optional

# Hues are tuned to one perceived lightness so no species shouts over another.
SPECIES = ["#3D5BD9", "#E2552D", "#1E9E78", "#D79B14", "#8A5CC2", "#1798AA"]
MATERIALS = ["#7A8680", "#1E9E78", "#E2552D", "#3D5BD9", "#D79B14", "#8A5CC2", "#A38A62", "#1798AA"]

LIGHT = dict(bg="#F3F0E9", paper="#FBFAF6", ink="#1A1D1B", mute="#8C8F89", hair="#E2DED4",
             wall="#2A2F2C", good="#1E9E78", glow=0.0, shadow=0.22)
DARK = dict(bg="#0E1311", paper="#121816", ink="#E8EFEA", mute="#76847D", hair="#1E2724",
            wall="#2E3935", good="#5BD39A", glow=0.55, shadow=0.0)

# legacy aliases (older code and the HTML page use these names)
for _t in (LIGHT, DARK):
    _t["panel"], _t["grid"], _t["line"] = _t["paper"], _t["hair"], _t["hair"]

SANS = ["Inter", "Helvetica Neue", "Arial", "DejaVu Sans"]


def tokens(theme: str | dict = "light", overrides: Optional[dict] = None) -> dict:
    """Resolve 'light', 'dark', or a dict override onto a base theme token mapping."""
    if isinstance(theme, dict):
        base_name = theme.get("base", "light")
        extra = {k: v for k, v in theme.items() if k != "base"}
        if overrides:
            extra.update(overrides)
        return tokens(str(base_name), overrides=extra)
    if theme not in ("light", "dark"):
        raise ValueError("theme must be 'light' or 'dark'")
    base = LIGHT if theme == "light" else DARK
    if not overrides:
        return base
    merged = {**base, **overrides}
    merged["panel"], merged["grid"], merged["line"] = merged["paper"], merged["hair"], merged["hair"]
    return merged


def hex_to_rgb(h: str) -> tuple[int, int, int]:
    h = h.lstrip("#")
    return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)


def mix(a: str, b: str, t: float) -> str:
    """Blend colour ``a`` toward ``b`` by ``t`` (0..1)."""
    ra, rb = hex_to_rgb(a), hex_to_rgb(b)
    return "#%02x%02x%02x" % tuple(round(x + (y - x) * t) for x, y in zip(ra, rb))


def material_color(m, tk: dict) -> str:
    """Solid materials with no explicit colour take the wall ink of the theme."""
    if m.color:
        return m.color
    return tk["wall"]
