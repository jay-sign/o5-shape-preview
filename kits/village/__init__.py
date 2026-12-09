"""Multi-stage village settlement exploration & quest kit (evolab.village)."""

from __future__ import annotations

from ..base import Kit, register


def check_village(res: dict) -> dict:
    issues, notes = [], []
    if res.get("stages_avg", 0.0) <= 0.0:
        issues.append("village travellers made zero quest-stage progress")
    if res.get("generations", 0) < 6:
        notes.append("short evolution run (< 6 generations); increase generations or compare single-village vs multi-village generalization")
    return {"ok": not issues, "issues": issues, "notes": notes}


KIT = register(Kit(
    "village",
    "Multi-stage village quest & multi-environment generalization",
    check=check_village,
    tags=("village", "settlement", "quest", "generalization", "neural", "foraging", "evolab", "diorama"),
))
