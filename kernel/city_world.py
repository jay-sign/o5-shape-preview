"""A real place (OpenStreetMap), a template layout or the offline demo city as a project world.

``build(place, radius_m, out_dir)`` writes ``world.xml`` (roads, bridges and extruded buildings as MuJoCo geoms, in metres)
and ``world.png`` (the same place as a 2D map) into ``out_dir``. A named place that cannot be loaded raises ``CityWorldError``
with the reason; it is never swapped for the demo city, because the user asked for that place.
"""
from __future__ import annotations

from pathlib import Path

DEMO = ("demo", "synthetic")
TEMPLATES = ("grid", "radial", "roundabout", "parking_lot", "interchange", "campus")


class CityWorldError(RuntimeError):
    pass


def load_city(place: str, radius_m: float):
    import cityflow as us
    key = place.strip().lower()
    if key in DEMO:
        return us.City.synthetic()
    if key in TEMPLATES:
        return us.City.template(key)
    try:
        return us.City.load(place, radius=radius_m)
    except Exception as exc:
        raise CityWorldError(f"Could not load '{place}' from OpenStreetMap ({type(exc).__name__}: {str(exc)[:160]}). "
                             f"Check the name or the network, or use place='demo' for the offline demo city.") from exc


def build(place: str, radius_m: float, out_dir: str | Path, *, city=None) -> dict:
    from kernel.urban import city_to_mujoco_xml
    import cityflow as us
    if not (200 <= radius_m <= 6000):
        raise CityWorldError("radius_m must be 200-6000.")
    city = city or load_city(place, radius_m)
    if not city.edges:
        raise CityWorldError(f"'{place}' has no roads in the loaded area; try a larger radius.")
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    city_to_mujoco_xml(city, out / "world.xml", ground_size=float(radius_m) * 1.1)
    us.render_png(city, out / "world.png", size=(1400, 1400), dpi=100)
    return {"name": city.name, "roads": len(city.edges), "buildings": len(city.buildings), "files": ["world.xml", "world.png"]}
