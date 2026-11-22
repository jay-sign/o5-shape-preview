from ..base import Kit, register


def check_origin(res: dict) -> dict:
    issues = []
    if res.get("final_population", 99) < 5:
        issues.append("the population nearly died out before complexity could build up; use fewer hunters or more cells")
    if res.get("organ_gain", 1) <= 0:
        issues.append("organ count did not rise: run more steps or raise the pressure (hunters)")
    return {"ok": not issues, "issues": issues, "notes": []}


KIT = register(Kit("origin", "Origin of complexity", check=check_origin, tags=("origin of life", "evolution", "cells", "complexity", "organs", "morphology", "major transitions")))
