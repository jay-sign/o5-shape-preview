"""City & urban mobility kit: traffic assignment, IDM microsimulation, and venue dispersal."""

from __future__ import annotations

from ..base import Kit, register


def check_city(res: dict) -> dict:
    """Validate urban traffic / stadium dispersal outputs for realism and completion."""
    issues, notes = [], []
    if res.get("no_roads"):
        issues.append("the loaded road network had no drivable links")
    clear90 = res.get("clear90_min")
    duration_min = res.get("duration_min")
    if clear90 is not None and duration_min is not None and clear90 >= duration_min - 1.0:
        notes.append(f"90% clearance ({clear90:.0f} min) hit the simulation window ceiling ({duration_min:.0f} min); increase duration or check gridlock")
    if res.get("synthetic_fallback"):
        notes.append("used the offline demo district or synthetic grid rather than OpenStreetMap")
    return {"ok": not issues, "issues": issues, "notes": notes}


KIT = register(Kit(
    "city",
    "Urban traffic & venue dispersal",
    check=check_city,
    tags=("city", "traffic", "urban", "stadium", "event", "dispersal", "shuttle", "roundabout", "signal", "layout", "osm"),
))
