"""Off-road terrain car navigation & Evolution Strategies kit (agentforge.envs.terrain_driving)."""

from __future__ import annotations

from ..base import Kit, register


def check_driving(res: dict) -> dict:
    issues, notes = [], []
    if res.get("success_rate", 0.0) <= 0.0:
        issues.append("driver reached 0% goal completion across evaluated worlds")
    elif res.get("success_rate", 0.0) < 0.35:
        notes.append(f"low completion rate ({100 * res['success_rate']:.0f}%); try curriculum fine-tuning or easier terrain roughness")
    if res.get("rollover_rate", 0.0) > 0.35:
        notes.append("frequent side-slope rollovers detected (>35%); consider gentler terrain or slower steering")
    return {"ok": not issues, "issues": issues, "notes": notes}


KIT = register(Kit(
    "driving",
    "Off-road terrain car navigation & ES driver training",
    check=check_driving,
    tags=("car", "driving", "navigation", "terrain", "lidar", "offroad", "vehicle", "autonomous", "es"),
))
