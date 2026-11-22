from ..base import Kit, register


def check_chain(res: dict) -> dict:
    issues = []
    if not res.get("completes"):
        issues.append(f"the chain stalled after {res.get('fallen', 0)} of {res.get('n', 0)} dominoes (try a closer spacing or a gentler path)")
    return {"ok": not issues, "issues": issues, "notes": []}


KIT = register(Kit("chain_reaction", "Domino chain reactions", check=check_chain, tags=("domino", "chain reaction", "bell", "cascade", "rube goldberg")))
