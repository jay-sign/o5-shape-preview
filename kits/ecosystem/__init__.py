from ..base import Kit, register


def check_pond(res: dict) -> dict:
    """A pond that died out, or exploded, teaches nothing: say so rather than reporting it as an adaptation."""
    issues = []
    if res.get("final_cells", 1) <= 0:
        issues.append("every cell died out, so nothing could adapt: raise cells or lower hunters")
    elif res.get("final_cells", 0) >= 170:
        issues.append("the population sat at the cap of 170: raise hunters or lower the food")
    return {"ok": not issues, "issues": issues, "notes": []}


KIT = register(Kit("ecosystem", "Evolving ecosystems", check=check_pond, tags=("ecosystem", "pond", "evolution", "predator", "body", "morphology", "drought")))
