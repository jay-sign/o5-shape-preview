"""Real venues for the Stadium Night study: take a place from OpenStreetMap and turn it into a city with a stadium in it.

The map download runs wherever there is a network (your own machine); ``stadium_from_elements`` is pure and works on any
Overpass JSON, so a saved download can be reused offline."""
from __future__ import annotations

import gzip
import json
import math
from typing import Callable, Optional

import numpy as np

from . import geo
from .model import City
from .event import Stadium, set_stadium
from .model import UrbanSimError
from .osm import _cached, _ua, load_area, search_places


def _site_query(s, w, n, e) -> str:
    bb = f"{s:.6f},{w:.6f},{n:.6f},{e:.6f}"
    return f"""[out:json][timeout:90];
(
  way["leisure"="stadium"]({bb});
  way["building"="stadium"]({bb});
  relation["leisure"="stadium"]({bb});
  way["amenity"="parking"]({bb});
  node["railway"~"^(station|subway_entrance|tram_stop|halt)$"]({bb});
  node["public_transport"="station"]({bb});
  node["highway"="bus_stop"]({bb});
);
out geom tags;"""


def fetch_site_elements(lat: float, lon: float, radius: float = 1500.0, progress: Optional[Callable] = None, use_cache: bool = True) -> list:
    """Stadium, car parks and transit stops around a point, as Overpass elements (cached on disk)."""
    import requests
    dlat = radius / 111320.0
    dlon = radius / (111320.0 * max(math.cos(math.radians(lat)), 0.05))
    q = _site_query(lat - dlat, lon - dlon, lat + dlat, lon + dlon)
    path = _cached(q, "site")
    say = progress or (lambda m: None)
    if use_cache and path.exists():
        say("Reading cached venue data")
        return json.loads(gzip.open(path, "rt").read()).get("elements", [])
    say("Looking up the stadium, car parks and stations")
    from .osm import OVERPASS_MIRRORS
    err = []
    for url in OVERPASS_MIRRORS:
        try:
            r = requests.post(url, data={"data": q}, headers={"User-Agent": _ua()}, timeout=120)
            if r.status_code == 200 and r.text.lstrip().startswith("{"):
                data = r.json()
                with gzip.open(path, "wt") as f:
                    json.dump(data, f)
                return data.get("elements", [])
            err.append(f"HTTP {r.status_code}")
        except (requests.RequestException, ValueError) as exc:
            err.append(type(exc).__name__)
    raise UrbanSimError("Could not look up the venue (" + "; ".join(err) + ").")


def _poly(el, proj) -> Optional[np.ndarray]:
    geom = el.get("geometry")
    if not geom and el.get("members"):
        outer = [m for m in el["members"] if m.get("role") == "outer" and m.get("geometry")]
        geom = max(outer, key=lambda m: len(m["geometry"]))["geometry"] if outer else None
    if not geom or len(geom) < 3:
        return None
    x, y = proj.forward([p["lat"] for p in geom], [p["lon"] for p in geom])
    return np.column_stack([x, y])


def _area(p: np.ndarray) -> float:
    return float(abs(np.sum(p[:-1, 0] * p[1:, 1] - p[1:, 0] * p[:-1, 1]) + p[-1, 0] * p[0, 1] - p[0, 0] * p[-1, 1]) / 2.0)


def _resample(p: np.ndarray, n: int = 56) -> np.ndarray:
    """The outline as n evenly spaced points, so the page can scale it into stands and a roof."""
    q = np.vstack([p, p[:1]]) if np.hypot(*(p[0] - p[-1])) > 1e-6 else p
    seg = np.hypot(*np.diff(q, axis=0).T)
    cum = np.concatenate([[0.0], np.cumsum(seg)])
    u = np.linspace(0.0, cum[-1], n, endpoint=False)
    return np.column_stack([np.interp(u, cum, q[:, 0]), np.interp(u, cum, q[:, 1])])


def stadium_from_elements(city: City, elements: list, lat: float, lon: float, name: Optional[str] = None, attendance: Optional[int] = None,
                          capacity: Optional[int] = None, seed: int = 11) -> Stadium:
    """Describe the venue found in ``elements`` (the nearest stadium to the point, the large car parks and the stations around it).
    Anything missing is assumed and listed in ``Stadium.source``; the crowd itself is always modelled."""
    proj = geo.Projection(lat, lon)
    rng = np.random.default_rng(seed)
    notes = []
    stadiums = []
    for el in elements:
        t = el.get("tags", {})
        if t.get("leisure") == "stadium" or t.get("building") == "stadium":
            p = _poly(el, proj)
            if p is not None and _area(p) > 2500.0:
                stadiums.append((float(np.hypot(*p.mean(0))), p, t))
    if stadiums:
        _, poly, tags = min(stadiums, key=lambda s: s[0])
        outline = _resample(poly)
        cx, cy = outline.mean(0)
        nm = name or tags.get("name") or "Stadium"
        cap = capacity or int(float(tags.get("capacity", "0").replace(",", "") or 0)) or int(np.clip(_area(poly) * 0.22, 8000, 90000))
        if not capacity and not tags.get("capacity"):
            notes.append("capacity estimated from the footprint")
    else:
        cx, cy = 0.0, 0.0
        a, b = 115.0, 90.0
        ang = np.linspace(0, 2 * math.pi, 56, endpoint=False)
        outline = np.column_stack([cx + a * np.cos(ang), cy + b * np.sin(ang)])
        nm = name or "Stadium"
        cap = capacity or 30000
        notes.append("no stadium outline found: an oval stands in for it")
    attendance = int(attendance or cap * 0.85)
    oc = outline - [cx, cy]
    rad = float(np.max(np.hypot(oc[:, 0], oc[:, 1])))
    # gates: evenly around the outline, a little outside the wall
    ng = 5
    base_ang = rng.uniform(0, 2 * math.pi / ng)
    shares = rng.dirichlet(np.full(ng, 6.0))
    gates = []
    for i in range(ng):
        ang = base_ang + 2 * math.pi * i / ng
        d = oc / np.maximum(np.hypot(oc[:, 0], oc[:, 1])[:, None], 1e-6)
        k = int(np.argmax(d[:, 0] * math.cos(ang) + d[:, 1] * math.sin(ang)))
        gates.append(dict(name=f"Gate {chr(65 + i)}", x=float(cx + oc[k, 0] * 1.1), y=float(cy + oc[k, 1] * 1.1), share=float(shares[i])))
    # car parks: the biggest parking lots within walking distance
    lots = []
    for el in elements:
        if el.get("tags", {}).get("amenity") != "parking":
            continue
        p = _poly(el, proj)
        if p is None:
            continue
        ar = _area(p)
        c0 = p.mean(0)
        d = float(np.hypot(c0[0] - cx, c0[1] - cy))
        if ar < 1500.0 or d > 750.0 or d < rad * 0.9:
            continue
        capt = el["tags"].get("capacity")
        cp = int(capt) if capt and str(capt).isdigit() else int(ar / 26.0)
        lots.append((ar / (1.0 + d / 300.0), dict(poly=p, x=float(c0[0]), y=float(c0[1]), capacity=cp)))
    lots = [l for _, l in sorted(lots, key=lambda t: -t[0])[:5]]
    for i, l in enumerate(lots):
        l["name"] = f"Lot {chr(65 + i)}"
        pp = l["poly"]
        if len(pp) > 60:
            pp = pp[:: int(math.ceil(len(pp) / 60))]
        l["poly"] = [[float(x), float(y)] for x, y in pp]
        l["share"] = float(l["capacity"])
    if len(lots) < 3:
        notes.append("car parks assumed around the stadium")
        for i in range(4 - len(lots)):
            ang = math.radians(45 + 90 * (i + len(lots)))
            lx, ly = cx + (rad + 190.0) * math.cos(ang), cy + (rad + 190.0) * math.sin(ang)
            lots.append(dict(name=f"Lot {chr(65 + len(lots))}", x=float(lx), y=float(ly), capacity=1200, share=1200.0,
                             poly=[[lx - 55, ly - 38], [lx + 55, ly - 38], [lx + 55, ly + 38], [lx - 55, ly + 38]]))
    tot = sum(l["share"] for l in lots)
    for l in lots:
        l["share"] = l["share"] / tot
    # transit: nearest station, plus a shuttle bay on the nearest road about 450 m out
    transit = []
    stops = []
    for el in elements:
        t = el.get("tags", {})
        if el.get("type") == "node" and (t.get("railway") in ("station", "subway_entrance", "halt", "tram_stop") or t.get("public_transport") == "station"):
            x, y = proj.forward(el["lat"], el["lon"])
            d = float(np.hypot(x - cx, y - cy))
            if d < 1100.0:
                stops.append((d, float(x), float(y), t.get("name") or "Station", "metro"))
    for d, x, y, nm2, k in sorted(stops)[:2]:
        transit.append(dict(name=nm2, x=x, y=y, kind=k))
    if not transit:
        notes.append("no station nearby: a metro stop is assumed")
        ang = base_ang + math.pi / 5
        transit.append(dict(name="Station (assumed)", x=float(cx + 700 * math.cos(ang)), y=float(cy + 700 * math.sin(ang)), kind="metro"))
    ang = base_ang + math.pi * 0.9
    tx, ty = cx + 450.0 * math.cos(ang), cy + 450.0 * math.sin(ang)
    nid, _ = city.nearest_node(tx, ty)
    nx, ny = city.nodes[nid].x, city.nodes[nid].y
    transit.append(dict(name="Shuttle Bay", x=float(nx), y=float(ny), kind="bus"))
    st = Stadium(name=nm, x=float(cx), y=float(cy), outline=[[float(x), float(y)] for x, y in outline], capacity=int(cap), attendance=attendance,
                 gates=gates, lots=lots, transit=transit, source="osm" + ((" (" + "; ".join(notes) + ")") if notes else ""))
    return st


def fetch_site(query: Optional[str] = None, lat: Optional[float] = None, lon: Optional[float] = None, radius: float = 1700.0, name: Optional[str] = None,
               attendance: Optional[int] = None, capacity: Optional[int] = None, progress: Optional[Callable] = None) -> City:
    """Download a real place and describe the stadium in it. Give a search text (``"Sawai Mansingh Stadium, Jaipur"``) or a lat/lon."""
    say = progress or (lambda m: None)
    if lat is None or lon is None:
        if not query:
            raise ValueError("Give a search text or a lat/lon.")
        found = search_places(query, limit=3)
        if not found:
            raise UrbanSimError(f"Nothing found for {query!r}.")
        lat, lon = found[0].lat, found[0].lon
        name = name or found[0].short
        say(f"Found {found[0].short}")
    city = load_area(lat, lon, radius, name or "Venue", progress=progress)
    els = fetch_site_elements(lat, lon, radius, progress)
    st = stadium_from_elements(city, els, lat, lon, name=name, attendance=attendance, capacity=capacity)
    set_stadium(city, st)
    city.meta["place_note"] = "Map data © OpenStreetMap contributors (ODbL)"
    return city
