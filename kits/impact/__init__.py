from ..base import Kit, register

LIMIT_G = 40.0


def check_impact(res: dict) -> dict:
    issues = []
    if res.get("peak_g", 0) > LIMIT_G:
        issues.append(f"peak deceleration {res['peak_g']:.0f} g is above the {LIMIT_G:.0f} g survivable limit")
    if res.get("bottomed_out"):
        issues.append("the absorber bottomed out, so the rest of the energy hit the wall")
    return {"ok": not issues, "issues": issues, "notes": []}


KIT = register(Kit("impact", "High-speed impact and energy absorbers", check=check_impact, tags=("crash", "impact", "collision", "crumple", "foam", "absorber", "deceleration")))
