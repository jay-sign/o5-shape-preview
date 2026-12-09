from ..base import Kit, register

LIMIT_G = 40.0


def check_impact(res: dict) -> dict:
    issues, notes = [], []
    if res.get("peak_g", 0) > LIMIT_G:
        issues.append(f"peak deceleration {res['peak_g']:.0f} g is above the {LIMIT_G:.0f} g survivable limit")
    if res.get("bottomed_out"):
        issues.append("the absorber bottomed out, so the rest of the energy hit the wall")
    ratio = res.get("roof_strength_to_weight")
    if ratio is not None and ratio < 1.5:
        notes.append(f"roof strength-to-weight ratio {ratio:.2f}x is below the 1.5x structural threshold")
    crush_m = res.get("crush_m")
    if crush_m is not None and crush_m > 0.65:
        notes.append(f"severe roof intrusion ({crush_m:.2f} m) leaves minimal survival cell clearance")
    return {"ok": not issues, "issues": issues, "notes": notes}


KIT = register(Kit("impact", "High-speed impact, energy absorbers, and 3D structural car crush", check=check_impact,
                   tags=("crash", "impact", "collision", "crumple", "foam", "absorber", "deceleration", "crush", "roof", "chassis")))
