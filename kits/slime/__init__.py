"""Soft-body slime & multi-segment obstacle race kit (agentforge.evolve.slime & creatures)."""

from __future__ import annotations

from ..base import Kit, register


def check_slime(res: dict) -> dict:
    issues, notes = [], []
    if not res.get("best_progress_m", 0.0) > 0.1:
        issues.append("evolved population failed to advance more than 0.1 m on the obstacle course")
    if res.get("generations", 0) < 10:
        notes.append("fewer than 10 generations is a quick draft; run 30-80 generations for converged gaits and species diversity")
    return {"ok": not issues, "issues": issues, "notes": notes}


KIT = register(Kit(
    "slime",
    "Soft-body slime & articulated creature obstacle races",
    check=check_slime,
    tags=("slime", "soft body", "voxel", "amoeba", "race", "obstacle course", "spine", "evolution", "threejs"),
))
