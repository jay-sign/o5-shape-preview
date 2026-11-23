import json
from pathlib import Path

from ..base import Kit, register

_KEYS = ("gravity", "light", "temperature", "ocean", "hazard")


def _planets_from(data: dict) -> dict[str, dict]:
    return {n: {k: float(v[k]) for k in _KEYS} for n, v in data.items()
            if not n.startswith("_") and isinstance(v, dict) and all(isinstance(v.get(k), (int, float)) and not isinstance(v.get(k), bool) for k in _KEYS)}


# gravity m/s^2, light (food growth), temperature C, ocean share, hazard share: the bundled references/planets.json
PLANETS = _planets_from(json.loads((Path(__file__).parent / "references" / "planets.json").read_text(encoding="utf-8")))


def planets(project=None) -> tuple[dict[str, dict], str]:
    """The bundled planets plus the user's own ``references/planets.json`` (theirs add to or replace ours), and a note about
    any entry that was left out because it lacks one of the five numbers."""
    from ..base import get
    out = dict(PLANETS)
    note = ""
    if project is not None and get("alien") is not None:
        data, note = KIT.preset(project, "planets", use_bundled=False)
        mine = _planets_from(data)
        skipped = [n for n in data if not n.startswith("_") and n not in mine]
        if skipped:
            note = (note + " " if note else "") + f"Planets left out of references/planets.json (each needs {', '.join(_KEYS)} as numbers): {', '.join(skipped)}."
        out.update(mine)
    return out, note


def check_alien(res: dict) -> dict:
    issues = []
    for name in ("planet", "earth"):
        if res.get(name, {}).get("final_population", 99) < 5:
            issues.append(f"life on the {name} run nearly died out; make the planet gentler or run fewer steps")
    return {"ok": not issues, "issues": issues, "notes": []}


KIT = register(Kit("alien", "Life on another world", check=check_alien, tags=("alien", "planet", "gravity", "evolution", "life", "mars", "titan", "adaptation")))
