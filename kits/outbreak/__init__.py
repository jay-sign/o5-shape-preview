from ..base import Kit, register


def check_outbreak(res: dict) -> dict:
    issues = []
    base = res.get("baseline", {})
    if base.get("attack_rate", 1) < 0.05:
        issues.append("the baseline outbreak barely spread (under 5% infected); raise r0 or seed more cases so responses can be compared")
    if base.get("attack_rate", 0) > 0.98:
        issues.append("nearly everyone was infected in the baseline; lower r0 for a more informative comparison")
    return {"ok": not issues, "issues": issues, "notes": []}


KIT = register(Kit("outbreak", "Disease outbreak in a city", check=check_outbreak, tags=("outbreak", "epidemic", "disease", "infection", "vaccination", "lockdown", "school closure", "seir")))
