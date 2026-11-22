from ..base import Kit, register

PLANETS = {   # gravity m/s^2, light (food growth), temperature C, ocean share, hazard share
    "earth": dict(gravity=9.81, light=1.0, temperature=15, ocean=0.3, hazard=0.05),
    "mars": dict(gravity=3.71, light=0.45, temperature=-60, ocean=0.0, hazard=0.15),
    "titan": dict(gravity=1.35, light=0.15, temperature=-179, ocean=0.4, hazard=0.1),
    "super_earth": dict(gravity=19.6, light=0.9, temperature=25, ocean=0.6, hazard=0.05),
    "venus": dict(gravity=8.87, light=0.7, temperature=60, ocean=0.0, hazard=0.35),
    "ocean_world": dict(gravity=11.0, light=0.8, temperature=20, ocean=0.8, hazard=0.02),
}


def check_alien(res: dict) -> dict:
    issues = []
    for name in ("planet", "earth"):
        if res.get(name, {}).get("final_population", 99) < 5:
            issues.append(f"life on the {name} run nearly died out; make the planet gentler or run fewer steps")
    return {"ok": not issues, "issues": issues, "notes": []}


KIT = register(Kit("alien", "Life on another world", check=check_alien, tags=("alien", "planet", "gravity", "evolution", "life", "mars", "titan", "adaptation")))
