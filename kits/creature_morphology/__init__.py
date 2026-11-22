from ..base import Kit, register


def check_creature(res: dict) -> dict:
    """The evolved creature must move, stay up on terrain it never saw, and beat the unevolved body."""
    issues = []
    if res.get("unseen_distance_m", 0) < 1.0:
        issues.append(f"it walked only {res.get('unseen_distance_m', 0):.1f} m on unseen terrain")
    if res.get("unseen_falls", 0) > 3:
        issues.append(f"it fell on {res['unseen_falls']} of 6 unseen terrains")
    if res.get("unseen_distance_m", 0) <= res.get("unevolved_distance_m", 0):
        issues.append("it did no better than the unevolved mid-range body, so the search added little")
    return {"ok": not issues, "issues": issues, "notes": []}


KIT = register(Kit("creature_morphology", "Creature morphology evolution", check=check_creature,
                   tags=("creature", "morphology", "evolution", "terrain", "gravity", "map-elites", "cma-es", "mujoco")))
