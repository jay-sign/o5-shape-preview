from ..base import Kit, register


def check_society(res: dict) -> dict:
    issues = []
    for name, r in res.get("rules", {}).items():
        if r["final_population"] < 5:
            issues.append(f"the '{name}' society died out ({r['final_population']} left); lower the scarcity or run fewer steps")
    return {"ok": not issues, "issues": issues, "notes": []}


KIT = register(Kit("society", "Societies under different rules", check=check_society,
                   tags=("society", "rules", "cooperation", "inequality", "sharing", "raiding", "commons", "culture")))
