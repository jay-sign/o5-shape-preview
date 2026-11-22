from ..base import Kit, register


def check_crowd(res: dict) -> dict:
    """Every strategy should be run on enough people, and a strategy that clears nobody means the layout has no way out."""
    issues = []
    for k, v in res.items():
        if k.endswith("_completion") and v <= 0:
            issues.append(f"{k[:-11]} never cleared the room: check that the layout has a reachable exit")
    return {"ok": not issues, "issues": issues, "notes": []}


KIT = register(Kit("crowd", "Crowds and evacuation", check=check_crowd, tags=("evacuation", "crowd", "exit", "people", "egress")))
