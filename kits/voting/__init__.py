from ..base import Kit, register


def check_voting(res: dict) -> dict:
    """A study is only as good as its checks: every validation must pass, and the verdict must be separated from noise."""
    issues, notes = [], []
    for name in res.get("failed_checks", []):
        issues.append(f"validation failed: {name}. Do not trust the numbers until it passes")
    if res.get("capped"):
        notes.append("these societies stopped at the election cap before the intervals reached the target: " + ", ".join(res["capped"]) + ". More elections would tighten them")
    if res.get("tie_for_first"):
        notes.append(f"{res['tie_for_first']} cannot be separated at the top: report them as tied, not ranked")
    if res.get("n_elections", 1) < 300:
        notes.append("fewer than 300 elections per society is a draft: use it to look, not to conclude")
    return {"ok": not issues, "issues": issues, "notes": notes}


KIT = register(Kit("voting", "Voting systems on a 2D political world", check=check_voting,
                   tags=("voting", "election", "ballot", "electoral", "plurality", "ranked choice", "approval", "condorcet", "democracy")))
