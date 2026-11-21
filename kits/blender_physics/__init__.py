from ..base import Kit, register


def check_physics(res: dict) -> dict:
    """Reads the quality verdict that the Blender physics run already produced."""
    q = (res.get("quality") or {})
    issues = list((q.get("final") or {}).get("problems", []))
    if q and not q.get("passed", True) and not issues:
        issues.append("the render did not pass the frame check")
    return {"ok": not issues, "issues": issues, "notes": [res.get("note", "")] if res.get("note") else []}


KIT = register(Kit("blender_physics", "Blender rigid-body physics scenes", check=check_physics,
                   tags=("blender", "physics", "tower", "collapse", "drop", "vehicle", "room", "shake", "rigid body")))
