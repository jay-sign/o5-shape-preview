"""Soft-body 6x5 grid creature evolution & Gait Lab kit (evolab.creatures)."""

from __future__ import annotations

from ..base import Kit, register


def check_soft_creatures(res: dict) -> dict:
    issues, notes = [], []
    best_score = float(res.get("best_score", 0.0))
    if best_score <= 0.0:
        issues.append("best soft-body creature achieved <= 0 progress/fitness")
    if res.get("generations", 0) < 8:
        notes.append("fewer than 8 generations is a draft; evolve 20-40 generations for specialized bones, muscles, and reactive senses")
    return {"ok": not issues, "issues": issues, "notes": notes}


KIT = register(Kit(
    "soft_creatures",
    "6x5 gel/bone/muscle soft-body creatures & Gait Lab",
    check=check_soft_creatures,
    tags=("soft body", "gait", "gel", "muscle", "creatures", "hurdles", "hills", "ice", "sand", "exploratory"),
))
