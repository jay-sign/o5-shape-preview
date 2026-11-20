"""Free geographic data, one source (OpenStreetMap): Nominatim place search + Overpass download of roads, buildings, water, parks.

No API keys. Everything is cached under ``~/.cache/urbansim`` (override with ``URBANSIM_CACHE``).
Please respect the public servers' usage policies: results are cached and requests are rate limited.
"""
from __future__ import annotations

import gzip
import hashlib
import json
import math
import os
import re
import time
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Optional

import numpy as np
import requests

from . import geo
from .config import ROAD_DEFAULTS, USE_FLOORS
from .model import Area, Building, City, Edge, Node, UrbanSimError

USER_AGENT = "urbansim-toolkit/0.1 (open-source urban traffic simulation; python-requests)"
NOMINATIM = "https://nominatim.openstreetmap.org/search"
OVERPASS_MIRRORS = [os.environ.get("URBANSIM_OVERPASS", "https://overpass-api.de/api/interpreter")]  # one map server
_last_nominatim = 0.0


def cache_dir() -> Path:
    p = Path(os.environ.get("URBANSIM_CACHE", Path.home() / ".cache" / "urbansim"))
    p.mkdir(parents=True, exist_ok=True)
    return p


def _cached(key: str, kind: str) -> Path:
    d = cache_dir() / kind
    d.mkdir(exist_ok=True)
    return d / (hashlib.sha1(key.encode()).hexdigest() + ".json.gz")


@dataclass
class Place:
    name: str
    lat: float
    lon: float
    bbox: tuple  # south, north, west, east
    kind: str = ""
    osm: str = ""

    def __str__(self):
        return f"{self.name} [{self.kind}] ({self.lat:.4f}, {self.lon:.4f})"

    @property
    def short(self) -> str:
        return ", ".join(self.name.split(", ")[:2])


_COORD = re.compile(r"^\s*(-?\d+(?:\.\d+)?)\s*[,;/ ]\s*(-?\d+(?:\.\d+)?)\s*$")


def _ua() -> str:
    return os.environ.get("URBANSIM_USER_AGENT", USER_AGENT)


def _get(url, **kw):
    r = requests.get(url, headers={"User-Agent": _ua(), "Accept-Language": "en"}, timeout=25, **kw)
    r.raise_for_status()
    return r.json()


def _nominatim(q, limit):
    global _last_nominatim
    wait = 1.1 - (time.time() - _last_nominatim)
    if wait > 0:
        time.sleep(wait)
    data = _get(NOMINATIM, params=dict(q=q, format="jsonv2", limit=limit, addressdetails=0))
    _last_nominatim = time.time()
    return [Place(d.get("display_name", q), float(d["lat"]), float(d["lon"]),
                  tuple(float(v) for v in d["boundingbox"]), f"{d.get('category', '')}/{d.get('type', '')}",
                  f"{d.get('osm_type', '')}/{d.get('osm_id', '')}") for d in data]


PROVIDERS = [("Nominatim", _nominatim)]  # one geocoder: OpenStreetMap Nominatim


def search_places(query: str, limit: int = 8, cache: bool = True) -> list[Place]:
    """Find a place. Accepts a name ("Jaipur", "Heathrow Airport") or coordinates ("26.9124, 75.7873").

    Uses OpenStreetMap Nominatim only. Successful searches are cached."""
    m = _COORD.match(query)
    if m:
        lat, lon = float(m.group(1)), float(m.group(2))
        if abs(lat) <= 90 and abs(lon) <= 180:
            return [Place(f"{lat:.5f}, {lon:.5f}", lat, lon, (lat - .01, lat + .01, lon - .01, lon + .01), "coordinates")]
    path = _cached(f"{query.strip().lower()}|{limit}", "search")
    if cache and path.exists():
        try:
            return [Place(**{**d, "bbox": tuple(d["bbox"])}) for d in json.loads(gzip.open(path, "rt").read())]
        except Exception:
            pass
    errors = []
    for name, fn in PROVIDERS:
        try:
            places = [p for p in fn(query.strip(), limit)][:limit]
        except Exception as exc:
            errors.append(f"{name}: {type(exc).__name__}: {str(exc)[:110]}")
            continue
        if places:
            with gzip.open(path, "wt") as f:
                json.dump([p.__dict__ for p in places], f)
            return places
        errors.append(f"{name}: no match")
    if all("no match" in e for e in errors):
        return []
    raise UrbanSimError("Place search failed:\n  " + "\n  ".join(errors) +
                        "\nYou can still type coordinates like '26.9124, 75.7873', or run urbansim.diagnose().")


def diagnose() -> dict:
    """Test every external service the toolkit uses and print what works from *your* connection."""
    res = {}
    for name, fn in PROVIDERS:
        t = time.time()
        try:
            n = len(fn("Jaipur", 3))
            res[name] = f"OK ({n} results, {time.time() - t:.1f}s)"
        except Exception as exc:
            res[name] = f"FAIL {type(exc).__name__}: {str(exc)[:120]}"
    for url in OVERPASS_MIRRORS:
        t = time.time()
        try:
            r = requests.post(url, data={"data": "[out:json][timeout:10];node(1);out;"},
                              headers={"User-Agent": _ua()}, timeout=25)
            res["Overpass " + url.split("/")[2]] = f"{'OK' if r.status_code == 200 else 'HTTP ' + str(r.status_code)} ({time.time() - t:.1f}s)"
        except Exception as exc:
            res["Overpass " + url.split("/")[2]] = f"FAIL {type(exc).__name__}: {str(exc)[:100]}"
    for k, v in res.items():
        print(f"{k:<32}{v}")
    return res


def _query(s, w, n, e, detail="normal", timeout=180):
    bb = f"{s:.6f},{w:.6f},{n:.6f},{e:.6f}"
    hw = ("motorway|trunk|primary|secondary|tertiary|unclassified|residential|living_street|service|track|"
          "motorway_link|trunk_link|primary_link|secondary_link|tertiary_link")
    svc = "" if detail == "full" else '["service"!~"^(driveway|parking_aisle|drive-through|emergency_access)$"]'
    return f"""[out:json][timeout:{timeout}];
(
  way["highway"~"^({hw})$"]["area"!="yes"]["access"!~"^(private|no)$"]{svc}({bb});
  way["aeroway"~"^(runway|taxiway)$"]({bb});
  node["highway"~"^(traffic_signals|stop|mini_roundabout)$"]({bb});
  way["building"]({bb});
  way["natural"~"^(water|wood|scrub)$"]({bb});
  way["waterway"="riverbank"]({bb});
  way["leisure"~"^(park|garden|playground|pitch|golf_course)$"]({bb});
  way["landuse"~"^(grass|forest|recreation_ground|village_green|meadow|farmland|orchard|vineyard|reservoir|basin)$"]({bb});
  way["aeroway"="apron"]({bb});
  way["amenity"="parking"]({bb});
  relation["natural"="water"]({bb});
  relation["building"]({bb});
  relation["leisure"="park"]({bb});
);
out geom;"""


def _fetch_single(q, path, say):
    errors = []
    for attempt in range(2):
        for url in OVERPASS_MIRRORS:
            say(f"Downloading map data from {url.split('/')[2]}")
            try:
                r = requests.post(url, data={"data": q}, headers={"User-Agent": _ua()}, timeout=240)
                if r.status_code == 200 and r.text.lstrip().startswith("{"):
                    data = r.json()
                    with gzip.open(path, "wt") as f:
                        json.dump(data, f)
                    return data
                errors.append(f"{url.split('/')[2]}: HTTP {r.status_code}")
            except (requests.RequestException, ValueError) as exc:
                errors.append(f"{url.split('/')[2]}: {type(exc).__name__}")
        time.sleep(2)
    raise UrbanSimError("; ".join(errors[:5]))


def fetch_overpass(s, w, n, e, progress: Optional[Callable[[str], None]] = None, use_cache=True,
                   detail="normal", _depth=0) -> dict:
    """Download OSM features for a bbox. If the server rejects the area (too big/busy), it is split into
    four tiles, each fetched and cached separately, then merged."""
    q = _query(s, w, n, e, detail)
    path = _cached(q, "overpass")
    say = progress or (lambda m: None)
    if use_cache and path.exists():
        say("Reading cached map data")
        return json.loads(gzip.open(path, "rt").read())
    try:
        return _fetch_single(q, path, say)
    except UrbanSimError as exc:
        if _depth >= 1:
            raise UrbanSimError(f"Could not download map data ({exc}). Run urbansim.diagnose() to see which "
                                "services your connection can reach, try again later, or use City.synthetic().")
        say("Server busy: fetching the area in four smaller requests")
        ms, mw = (s + n) / 2, (w + e) / 2
        merged: dict = {}
        for (a, b, c, d) in ((s, w, ms, mw), (s, mw, ms, e), (ms, w, n, mw), (ms, mw, n, e)):
            part = fetch_overpass(a, b, c, d, progress, use_cache, detail, _depth + 1)
            for el in part.get("elements", []):
                merged[(el["type"], el["id"])] = el
        return {"elements": list(merged.values())}


# ---------------------------------------------------------------------------------------------- parsing
def _num(v, default=None):
    if v is None:
        return default
    m = re.match(r"\s*([0-9]+(?:\.[0-9]+)?)", str(v).replace(",", "."))
    return float(m.group(1)) if m else default


def _speed(tags, default):
    v = tags.get("maxspeed")
    if not v:
        return default
    f = _num(v)
    if f is None:
        return default
    return f * 1.609 if "mph" in str(v) else f


_USE_MAP = {
    "residential": ("house", "residential", "apartments", "detached", "terrace", "dormitory", "semidetached_house",
                    "bungalow", "static_caravan", "farm", "cabin"),
    "commercial": ("commercial", "hotel", "kiosk", "supermarket"),
    "retail": ("retail",),
    "office": ("office",),
    "industrial": ("industrial", "warehouse", "factory", "manufacture", "service", "garage", "garages", "hangar"),
    "civic": ("school", "hospital", "university", "public", "civic", "church", "cathedral", "chapel",
              "train_station", "government", "kindergarten", "college", "stadium", "mosque", "temple", "synagogue"),
}


def _building_use(tags, area):
    b = tags.get("building", "yes")
    for use, keys in _USE_MAP.items():
        if b in keys:
            return use
    if tags.get("shop"):
        return "retail"
    if tags.get("office"):
        return "office"
    if tags.get("amenity") in ("school", "hospital", "university", "townhall", "library", "place_of_worship"):
        return "civic"
    if tags.get("amenity") in ("restaurant", "cafe", "bank", "bar", "pub", "fast_food", "cinema"):
        return "commercial"
    return "residential" if area < 350 else "mixed"


def _ring(geom, proj):
    if not geom or len(geom) < 4:
        return None
    pts = [(g["lat"], g["lon"]) for g in geom if g]
    if len(pts) < 4:
        return None
    ll = np.array(pts)
    x, y = proj.forward(ll[:, 0], ll[:, 1])
    xy = np.stack([x, y], axis=1)
    if np.hypot(*(xy[0] - xy[-1])) > 0.5:
        return None
    xy = xy[:-1]
    return xy if len(xy) >= 3 else None


def _style_for(bid: int, area: float, floors: float) -> int:
    r = (bid * 2654435761) % 100
    if area < 45:
        return 0
    if floors >= 9:
        return 2 if r < 45 else (1 if r < 70 else 0)
    return 0 if r < 58 else (1 if r < 82 else 2)


def build_city(data: dict, proj: geo.Projection, name: str, bounds) -> City:
    city = City(name, proj)
    city.bounds = bounds
    elems = data.get("elements", [])
    node_tags: dict[int, str] = {}
    road_ways = []
    for el in elems:
        t = el.get("tags", {})
        if el["type"] == "node":
            h = t.get("highway")
            node_tags[el["id"]] = {"traffic_signals": "signal", "stop": "stop", "mini_roundabout": "roundabout"}.get(h)
        elif el["type"] == "way" and ("highway" in t or t.get("aeroway") in ("runway", "taxiway")) \
                and el.get("nodes") and el.get("geometry"):
            road_ways.append(el)

    # ---- roads: split ways at junctions
    usage: Counter = Counter()
    for w in road_ways:
        for nid in w["nodes"]:
            usage[nid] += 1
    for w in road_ways:
        usage[w["nodes"][0]] += 1
        usage[w["nodes"][-1]] += 1
    split = {n for n, c in usage.items() if c >= 2} | {n for n, v in node_tags.items() if v}
    nmap: dict[int, int] = {}
    tags_by_node: dict[int, str] = {}

    def get_node(osm_id, xy):
        if osm_id not in nmap:
            nid = city._new("node")
            city.nodes[nid] = Node(nid, float(xy[0]), float(xy[1]), "auto")
            nmap[osm_id] = nid
            if node_tags.get(osm_id):
                tags_by_node[nid] = node_tags[osm_id]
        return nmap[osm_id]

    for w in road_ways:
        t = w["tags"]
        hw = t.get("highway") or {"runway": "trunk", "taxiway": "tertiary"}[t["aeroway"]]
        hw = "service" if hw == "track" else hw
        link = hw.endswith("_link")
        base = hw[:-5] if link else hw
        base = {"unclassified": "tertiary", "living_street": "residential"}.get(base, base)
        if base not in ROAD_DEFAULTS:
            continue
        d = ROAD_DEFAULTS[base]
        ll = np.array([(g["lat"], g["lon"]) for g in w["geometry"]])
        if len(ll) != len(w["nodes"]) or len(ll) < 2:
            continue
        x, y = proj.forward(ll[:, 0], ll[:, 1])
        xy = np.stack([x, y], axis=1)
        rb = t.get("junction") in ("roundabout", "circular")
        ow = str(t.get("oneway", "")).lower()
        fwd, bwd = True, True
        if ow in ("yes", "true", "1") or rb or (base == "motorway" and ow != "no"):
            bwd = False
        elif ow in ("-1", "reverse"):
            fwd = False
        oneway = not (fwd and bwd)
        lanes_tag = _num(t.get("lanes"))
        if lanes_tag:
            lanes_dir = max(1, int(round(lanes_tag if oneway else lanes_tag / 2)))
        else:
            lanes_dir = 1 if link else d["lanes"]
        lanes_f = int(_num(t.get("lanes:forward"), lanes_dir))
        lanes_b = int(_num(t.get("lanes:backward"), lanes_dir))
        speed = _speed(t, 50.0 if link else d["speed"])
        if t.get("aeroway") == "runway":
            lanes_f = lanes_b = 2
            speed = 120.0
        bridge = t.get("bridge", "no") not in ("no", "")
        tunnel = t.get("tunnel", "no") not in ("no", "") or t.get("covered") == "yes"
        try:
            layer = int(float(t.get("layer")))
        except (TypeError, ValueError):
            layer = 1 if bridge else (-1 if tunnel else 0)
        nm = t.get("name") or t.get("ref", "") or {"runway": "Runway", "taxiway": "Taxiway"}.get(t.get("aeroway"), "")
        ids = w["nodes"]
        start = 0
        for i in range(1, len(ids)):
            if ids[i] in split or i == len(ids) - 1:
                pts = xy[start:i + 1]
                if geo.polyline_length(pts) >= 1.0 and ids[start] != ids[i]:
                    u = get_node(ids[start], pts[0])
                    v = get_node(ids[i], pts[-1])
                    seg = city._new("seg")
                    kw = dict(link=link, bridge=bridge, tunnel=tunnel, layer=layer, roundabout=rb, name=nm)
                    if fwd:
                        e = Edge(city._new("edge"), seg, u, v, base, pts.copy(), lanes_f, speed, **kw)
                        city.edges[e.id] = e
                    if bwd:
                        e = Edge(city._new("edge"), seg, v, u, base, pts[::-1].copy(), lanes_b, speed, **kw)
                        city.edges[e.id] = e
                start = i
    city.meta["node_tags"] = tags_by_node

    # ---- buildings and land cover
    def add_building(ring, tags, osm_id):
        if ring is None:
            return
        a = abs(geo.polygon_area(ring))
        if a < 12:
            return
        use = _building_use(tags, a)
        floors = None
        h = _num(tags.get("height"))
        if h:
            floors = max(1.0, h / 3.2)
        lv = _num(tags.get("building:levels"))
        if lv:
            floors = max(1.0, lv)
        if floors is None:
            floors = float(USE_FLOORS.get(use, 2))
            if use in ("residential", "mixed") and a > 600:
                floors = 5.0
        bid = city._new("bld")
        city.buildings[bid] = Building(bid, ring, use, float(floors), False, _style_for(osm_id, a, floors),
                                       tags.get("name", ""))

    def area_kind(t):
        if t.get("natural") == "water" or t.get("waterway") == "riverbank" or t.get("landuse") in ("reservoir", "basin"):
            return "water"
        if t.get("natural") in ("wood", "scrub") or t.get("landuse") == "forest":
            return "wood"
        if t.get("landuse") in ("farmland", "meadow", "orchard", "vineyard"):
            return "field"
        if t.get("aeroway") == "apron" or t.get("amenity") == "parking":
            return "paved"
        if t.get("leisure") or t.get("landuse"):
            return "park"
        return None

    for el in elems:
        t = el.get("tags", {})
        if el["type"] == "way" and "highway" not in t and t.get("aeroway") not in ("runway", "taxiway"):
            ring = _ring(el.get("geometry"), proj)
            if ring is None:
                continue
            if "building" in t:
                add_building(ring, t, el["id"])
            elif area_kind(t):
                city.areas.append(Area(area_kind(t), ring))
        elif el["type"] == "relation":
            for m in el.get("members", []):
                if m.get("role") != "outer" or m.get("type") != "way":
                    continue
                ring = _ring(m.get("geometry"), proj)
                if ring is None:
                    continue
                if "building" in t:
                    add_building(ring, t, el["id"] + m.get("ref", 0))
                elif area_kind(t):
                    city.areas.append(Area(area_kind(t), ring))
    city._sync_ids()
    city._auto_controls()
    return city


def load_area(lat: float, lon: float, radius: float, name: str, progress=None, detail: str = "normal") -> City:
    radius = float(min(max(radius, 200.0), 6000.0))
    dlat = radius / 111320.0
    dlon = radius / (111320.0 * max(math.cos(math.radians(lat)), 0.05))
    s, n, w, e = lat - dlat, lat + dlat, lon - dlon, lon + dlon
    data = fetch_overpass(s, w, n, e, progress, detail=detail)
    proj = geo.Projection(lat, lon)
    city = build_city(data, proj, name, (-radius, -radius, radius, radius))
    if not city.edges:
        raise UrbanSimError("No drivable roads were found here. Try a larger radius or a different spot.")
    if progress:
        progress(f"Loaded {len(city.edges)} road segments and {len(city.buildings)} buildings")
    city.meta.update(source="OpenStreetMap contributors (ODbL)", lat=lat, lon=lon, radius=radius)
    return city


def load_place(place: Place, radius: float = 1500.0, progress=None, detail: str = "normal") -> City:
    return load_area(place.lat, place.lon, radius, place.short, progress, detail)
