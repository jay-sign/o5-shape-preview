"""City data model: road graph, buildings, land cover, and every editing operation.

Geometry is stored in local metres (see :class:`cityflow.geo.Projection`).  Arrays inside objects are
treated as immutable (always replaced, never edited in place) which makes snapshots, undo and
``City.fork`` cheap shallow copies.
"""
from __future__ import annotations

import copy
import functools
import gzip
import json
import math
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable, Optional, Sequence, Union

import numpy as np
from matplotlib.path import Path as MPath

from . import geo, shapes
from .config import AREA_KINDS, CONTROLS, LAND_USES, RANK, ROAD_DEFAULTS, USE_FLOORS


class UrbanSimError(Exception):
    """Base error for the toolkit."""


@dataclass(eq=False)
class Node:
    id: int
    x: float
    y: float
    control: str = "free"  # free | priority | signal | stop | roundabout
    cycle: float = 60.0    # signal cycle length (s)
    split: float = 0.5     # share of the cycle given to the east-west phase


@dataclass(eq=False)
class Edge:
    """One *directed* lane-group of a road. Two-way roads are two edges sharing ``seg``."""
    id: int
    seg: int
    u: int
    v: int
    road: str
    geom: np.ndarray
    lanes: int
    speed: float  # km/h
    link: bool = False
    bridge: bool = False
    tunnel: bool = False
    layer: int = 0
    roundabout: bool = False
    name: str = ""
    cap_override: Optional[float] = None  # veh/h for the whole edge
    orig: int = -1  # id of the baseline edge this one descends from (for scenario diffs)
    added: bool = False
    length: float = 0.0

    def __post_init__(self):
        self.bridge, self.tunnel, self.link = bool(self.bridge), bool(self.tunnel), bool(self.link)
        self.roundabout, self.added, self.layer = bool(self.roundabout), bool(self.added), int(self.layer)
        if not self.length:
            self.length = max(geo.polyline_length(self.geom), 1.0)
        if self.orig < 0:
            self.orig = self.id

    @property
    def rank(self) -> int:
        return RANK[self.road]

    @property
    def capacity(self) -> float:
        if self.cap_override is not None:
            return float(self.cap_override)
        return self.lanes * ROAD_DEFAULTS[self.road]["cap"] * (0.7 if self.link else 1.0)

    @property
    def elevated(self) -> bool:
        return self.bridge or self.layer > 0

    @property
    def label(self) -> str:
        return self.name or f"{self.road} #{self.id}"


@dataclass(eq=False)
class Building:
    id: int
    poly: np.ndarray
    use: str = "mixed"
    floors: float = 3.0
    added: bool = False
    style: int = 0  # corner style when drawn: 0 sharp, 1 chamfer, 2 round
    name: str = ""

    def __post_init__(self):
        self.area = abs(geo.polygon_area(self.poly))
        self.centroid = geo.polygon_centroid(self.poly)

    @property
    def height(self) -> float:
        return self.floors * 3.2

    @property
    def gfa(self) -> float:
        return self.area * max(self.floors, 1.0)


@dataclass(eq=False)
class Area:
    kind: str  # water | park
    poly: np.ndarray


def _edit(fn):
    """Decorator: snapshot for undo, invalidate caches and stale results (outermost call only)."""
    @functools.wraps(fn)
    def wrapper(self, *a, **k):
        outer = self._depth == 0
        snap = self._snapshot() if outer else None
        self._depth += 1
        try:
            out = fn(self, *a, **k)
        finally:
            self._depth -= 1
            self._cache.clear()
        if outer:
            self._undo.append(snap)
            self._undo = self._undo[-60:]
            self._redo.clear()
            self._dirty()
        return out
    return wrapper


Point = Union[int, Sequence[float]]


class City:
    """A city (or town, or any area) with its infrastructure, ready to edit and simulate."""

    def __init__(self, name: str = "city", projection: Optional[geo.Projection] = None):
        self.name = name
        self.scenario = name
        self.parent: Optional[str] = None
        self.projection = projection or geo.Projection(0.0, 0.0)
        self.nodes: dict[int, Node] = {}
        self.edges: dict[int, Edge] = {}
        self.buildings: dict[int, Building] = {}
        self.areas: list[Area] = []
        self.bounds = (-1000.0, -1000.0, 1000.0, 1000.0)
        self.demand_scale: Optional[float] = None
        self.demand_params = dict(zone_size=None, beta=0.07, external_share=0.12)
        self.edit_log: list[dict] = []
        self.custom: dict = dict(zones=[], flows=[], incidents=[])
        self.sim_opts: dict = dict(demand_mode="auto", vehicle_mix={"car": 0.92, "truck": 0.06, "bus": 0.02},
                                   profile=None)
        self.results: dict = {}
        self.meta: dict = {}
        self._undo: list = []
        self._redo: list = []
        self._depth = 0
        self._cache: dict = {}
        self._ids = dict(node=0, edge=0, seg=0, bld=0)

    # ------------------------------------------------------------------ construction
    @staticmethod
    def search(query: str, limit: int = 8):
        """Find places worldwide via OpenStreetMap Nominatim (free, no key)."""
        from .osm import search_places
        return search_places(query, limit=limit)

    @classmethod
    def load(cls, place, radius: float = 1500.0, progress=None, calibrate: bool = True,
             detail: str = "normal") -> "City":
        """Download (or read from cache) a place: ``City.load("Savona, Italy", radius=1500)``.

        ``place`` is a search string or a :class:`cityflow.osm.Place` returned by :meth:`search`.
        """
        from .osm import Place, load_place
        if isinstance(place, str):
            hits = cls.search(place, limit=1)
            if not hits:
                raise UrbanSimError(f"No place found for {place!r}")
            place = hits[0]
        assert isinstance(place, Place)
        city = load_place(place, radius=radius, progress=progress, detail=detail)
        return city.finalize(calibrate)

    from_place = load

    @classmethod
    def from_point(cls, lat: float, lon: float, radius: float = 1500.0, name: str = "", progress=None,
                   detail: str = "normal"):
        from .osm import load_area
        return load_area(lat, lon, radius, name or f"{lat:.4f},{lon:.4f}", progress=progress, detail=detail).finalize()

    @classmethod
    def from_bbox(cls, south: float, west: float, north: float, east: float, name: str = "", progress=None):
        lat, lon = (south + north) / 2, (west + east) / 2
        k = math.cos(math.radians(lat))
        r = max((north - south) * 111320 / 2, (east - west) * 111320 * k / 2)
        return cls.from_point(lat, lon, r, name or "bbox", progress=progress)

    @classmethod
    def synthetic(cls, seed: int = 7, size: float = 3000.0, name: str = "Harbor Demo") -> "City":
        """Offline demo city with a river, bridges, an elevated highway and varied buildings."""
        from .synthetic import make_city
        return make_city(seed=seed, size=size, name=name).finalize()

    def finalize(self, calibrate: bool = True) -> "City":
        self._auto_controls()
        if calibrate and self.demand_scale is None and self.edges:
            try:
                from .assignment import calibrate_demand
                calibrate_demand(self)
            except Exception as exc:  # never block loading on calibration
                self.meta["calibration_error"] = str(exc)
        return self

    # ------------------------------------------------------------------ ids / caches
    def _new(self, kind: str) -> int:
        self._ids[kind] += 1
        return self._ids[kind]

    def _sync_ids(self):
        self._ids["node"] = max([0, *self.nodes])
        self._ids["edge"] = max([0, *self.edges])
        self._ids["seg"] = max([0, *(e.seg for e in self.edges.values())])
        self._ids["bld"] = max([0, *self.buildings])

    def _dirty(self):
        self._cache.clear()
        self.results.clear()

    def _snapshot(self):
        return dict(
            nodes={k: copy.copy(v) for k, v in self.nodes.items()},
            edges={k: copy.copy(v) for k, v in self.edges.items()},
            buildings=dict(self.buildings),  # buildings are never mutated except via replace below
            areas=list(self.areas), custom=copy.deepcopy(self.custom),
            ids=dict(self._ids), log=list(self.edit_log),
        )

    def _restore(self, snap):
        self.nodes, self.edges = snap["nodes"], snap["edges"]
        self.buildings, self._ids, self.edit_log = snap["buildings"], snap["ids"], snap["log"]
        self.areas, self.custom = snap["areas"], snap["custom"]
        self._dirty()

    def undo(self) -> bool:
        if not self._undo:
            return False
        self._redo.append(self._snapshot())
        self._restore(self._undo.pop())
        return True

    def redo(self) -> bool:
        if not self._redo:
            return False
        self._undo.append(self._snapshot())
        self._restore(self._redo.pop())
        return True

    def _record(self, text: str, op: str, **data):
        self.edit_log.append(dict(op=op, text=text, **data))

    def fork(self, name: Optional[str] = None) -> "City":
        """Cheap independent copy to edit as a new scenario. Keeps ids so scenarios stay comparable."""
        c = City(self.name, self.projection)
        c.scenario = name or f"{self.scenario}-copy"
        c.parent = self.scenario
        c.nodes = {k: copy.copy(v) for k, v in self.nodes.items()}
        c.edges = {k: copy.copy(v) for k, v in self.edges.items()}
        c.buildings = dict(self.buildings)
        c.areas = list(self.areas)
        c.bounds, c.demand_scale = self.bounds, self.demand_scale
        c.demand_params = dict(self.demand_params)
        c.edit_log = list(self.edit_log)
        c.custom, c.sim_opts = copy.deepcopy(self.custom), copy.deepcopy(self.sim_opts)
        c.meta = dict(self.meta)
        c._ids = dict(self._ids)
        return c

    copy = fork

    # ------------------------------------------------------------------ spatial queries
    def _seg_arrays(self):
        if "segs" not in self._cache:
            a, b, eid = [], [], []
            for e in self.edges.values():
                if e.id != min(x.id for x in self._by_seg()[e.seg]):
                    continue  # one representative per two-way pair
                g = e.geom
                a.append(g[:-1]); b.append(g[1:]); eid.append(np.full(len(g) - 1, e.id))
            if a:
                self._cache["segs"] = (np.vstack(a), np.vstack(b), np.concatenate(eid))
            else:
                self._cache["segs"] = (np.zeros((0, 2)), np.zeros((0, 2)), np.zeros(0, int))
        return self._cache["segs"]

    def _by_seg(self) -> dict[int, list[Edge]]:
        if "by_seg" not in self._cache:
            d: dict[int, list[Edge]] = {}
            for e in self.edges.values():
                d.setdefault(e.seg, []).append(e)
            self._cache["by_seg"] = d
        return self._cache["by_seg"]

    def segment_edges(self, edge_id: int) -> list[Edge]:
        """All directed edges that belong to the same road segment (1 or 2)."""
        return list(self._by_seg().get(self.edges[edge_id].seg, [self.edges[edge_id]]))

    def twin(self, edge_id: int) -> Optional[Edge]:
        e = self.edges[edge_id]
        for o in self._by_seg().get(e.seg, []):
            if o.id != e.id and o.u == e.v and o.v == e.u:
                return o
        return None

    def nearest_edge(self, x: float, y: float, max_dist: float = math.inf, include_elevated: bool = True):
        """Return ``(edge_id, distance, arclength)`` of the closest road, or ``(None, inf, 0)``."""
        a, b, eid = self._seg_arrays()
        if len(eid) == 0:
            return None, math.inf, 0.0
        d, t, foot = geo.point_segments_distance((x, y), a, b)
        if not include_elevated:
            elev = np.array([self.edges[int(i)].elevated for i in eid])
            d = np.where(elev, np.inf, d)
        i = int(np.argmin(d))
        if d[i] > max_dist or not np.isfinite(d[i]):
            return None, math.inf, 0.0
        e = self.edges[int(eid[i])]
        _, s, _ = geo.project_on_polyline((x, y), e.geom)
        return e.id, float(d[i]), s

    def nearest_node(self, x: float, y: float, max_dist: float = math.inf):
        if "nodexy" not in self._cache:
            used = {n for e in self.edges.values() for n in (e.u, e.v)}
            ids = np.array([n for n in self.nodes if n in used], int)
            xy = np.array([[self.nodes[n].x, self.nodes[n].y] for n in ids]) if len(ids) else np.zeros((0, 2))
            self._cache["nodexy"] = (ids, xy)
        ids, xy = self._cache["nodexy"]
        if len(ids) == 0:
            return None, math.inf
        d = np.hypot(xy[:, 0] - x, xy[:, 1] - y)
        i = int(np.argmin(d))
        return (int(ids[i]), float(d[i])) if d[i] <= max_dist else (None, math.inf)

    def edges_in(self, bbox=None, circle=None) -> list[int]:
        """Edge ids (one per direction) whose midpoint lies inside a bbox ``(x0,y0,x1,y1)`` or circle ``(x,y,r)``."""
        out = []
        for e in self.edges.values():
            m = e.geom[len(e.geom) // 2]
            if bbox and bbox[0] <= m[0] <= bbox[2] and bbox[1] <= m[1] <= bbox[3]:
                out.append(e.id)
            elif circle and math.hypot(m[0] - circle[0], m[1] - circle[1]) <= circle[2]:
                out.append(e.id)
        return out

    def buildings_in(self, bbox=None, circle=None) -> list[int]:
        out = []
        for b in self.buildings.values():
            cx, cy = b.centroid
            if bbox and bbox[0] <= cx <= bbox[2] and bbox[1] <= cy <= bbox[3]:
                out.append(b.id)
            elif circle and math.hypot(cx - circle[0], cy - circle[1]) <= circle[2]:
                out.append(b.id)
        return out

    def nearest_building(self, x: float, y: float, max_dist: float = math.inf):
        if not self.buildings:
            return None, math.inf
        if "bxy" not in self._cache:
            ids = np.array(list(self.buildings))
            self._cache["bxy"] = (ids, np.array([self.buildings[i].centroid for i in ids]))
        ids, xy = self._cache["bxy"]
        d = np.hypot(xy[:, 0] - x, xy[:, 1] - y)
        i = int(np.argmin(d))
        return (int(ids[i]), float(d[i])) if d[i] <= max_dist else (None, math.inf)

    # ------------------------------------------------------------------ road editing
    def _prune_nodes(self):
        used = {n for e in self.edges.values() for n in (e.u, e.v)}
        for n in [n for n in self.nodes if n not in used]:
            del self.nodes[n]

    def _make_edge(self, seg, u, v, geom, road, lanes, speed, **kw) -> Edge:
        e = Edge(id=self._new("edge"), seg=seg, u=u, v=v, road=road, geom=np.asarray(geom, float),
                 lanes=int(lanes), speed=float(speed), **kw)
        self.edges[e.id] = e
        return e

    @_edit
    def remove_road(self, edge_id: int, both_directions: bool = True) -> list[int]:
        """Delete a road (both directions by default)."""
        if edge_id not in self.edges:
            raise UrbanSimError(f"Unknown edge {edge_id}")
        victims = self.segment_edges(edge_id) if both_directions else [self.edges[edge_id]]
        e0 = self.edges[edge_id]
        for e in victims:
            del self.edges[e.id]
        self._prune_nodes()
        self._record(f"Removed {e0.road} '{e0.label}' ({e0.length:.0f} m)", "remove_road", edge=edge_id)
        return [e.id for e in victims]

    @_edit
    def remove_roads(self, edge_ids: Iterable[int]) -> int:
        n = 0
        for i in list(edge_ids):
            if i in self.edges:
                n += len(self.remove_road(i))
        return n

    @_edit
    def add_road(self, points: Sequence[Point], road: str = "residential", lanes: Optional[int] = None,
                 speed: Optional[float] = None, oneway: bool = False, bridge: bool = False,
                 tunnel: bool = False, layer: Optional[int] = None, name: str = "",
                 snap: float = 22.0, link: bool = False) -> list[int]:
        """Add a road through ``points`` (node ids or ``(x, y)`` metres).

        End points snap to nearby nodes, or split a nearby road to create a junction.
        Bridges/flyovers (``bridge=True``) never connect mid-span, only at their ends.
        """
        if road not in ROAD_DEFAULTS:
            raise UrbanSimError(f"road must be one of {list(ROAD_DEFAULTS)}")
        pts = list(points)
        if len(pts) < 2:
            raise UrbanSimError("A road needs at least two points")
        d = ROAD_DEFAULTS[road]
        lanes = lanes or d["lanes"]
        speed = speed or d["speed"]
        u = self._resolve_endpoint(pts[0], snap)
        v = self._resolve_endpoint(pts[-1], snap)
        if u == v:
            raise UrbanSimError("Start and end resolve to the same junction")
        mid = [tuple(p) for p in pts[1:-1]]
        geom = np.array([(self.nodes[u].x, self.nodes[u].y), *mid, (self.nodes[v].x, self.nodes[v].y)])
        if layer is None:
            layer = 1 if bridge else (-1 if tunnel else 0)
        seg = self._new("seg")
        kw = dict(link=link, bridge=bridge, tunnel=tunnel, layer=layer, name=name, added=True)
        made = [self._make_edge(seg, u, v, geom, road, lanes, speed, **kw)]
        if not oneway:
            made.append(self._make_edge(seg, v, u, geom[::-1].copy(), road, lanes, speed, **kw))
        for e in made:
            e.orig = e.id
        self._auto_controls(only_nodes={u, v})
        self._record(f"Added {'one-way ' if oneway else ''}{road} {'bridge ' if bridge else ''}"
                     f"({made[0].length:.0f} m, {lanes} lane{'s' if lanes > 1 else ''})", "add_road",
                     edges=[e.id for e in made])
        return [e.id for e in made]

    def _resolve_endpoint(self, p: Point, snap: float) -> int:
        if isinstance(p, (int, np.integer)):
            if int(p) not in self.nodes:
                raise UrbanSimError(f"Unknown node {p}")
            return int(p)
        x, y = float(p[0]), float(p[1])
        n, d = self.nearest_node(x, y, snap)
        if n is not None:
            return n
        e, d, _ = self.nearest_edge(x, y, max_dist=snap, include_elevated=False)
        if e is not None:
            return self.split_edge(e, x, y)
        return self._add_node(x, y)

    def _add_node(self, x, y, control="free") -> int:
        n = Node(self._new("node"), float(x), float(y), control)
        self.nodes[n.id] = n
        return n.id

    @_edit
    def add_node(self, x: float, y: float, control: str = "free") -> int:
        return self._add_node(x, y, control)

    @_edit
    def split_edge(self, edge_id: int, x: float, y: float) -> int:
        """Insert a junction on a road at the point nearest ``(x, y)``. Returns the node id."""
        e = self.edges[edge_id]
        dist, s, foot = geo.project_on_polyline((x, y), e.geom)
        if s < 4.0:
            return e.u
        if s > e.length - 4.0:
            return e.v
        n = self._add_node(foot[0], foot[1], "priority")
        seg_a, seg_b = self._new("seg"), self._new("seg")
        for old in self.segment_edges(edge_id):
            so = s if old.id == e.id else old.length - s
            ga, gb = geo.split_polyline(old.geom, so)
            attrs = dict(road=old.road, lanes=old.lanes, speed=old.speed, link=old.link, bridge=old.bridge,
                         tunnel=old.tunnel, layer=old.layer, roundabout=old.roundabout, name=old.name,
                         cap_override=old.cap_override, added=old.added)
            fwd = old.id == e.id
            sa, sb = (seg_a, seg_b) if fwd else (seg_b, seg_a)
            a = self._make_edge(sa, old.u, n, ga, **attrs)
            b = self._make_edge(sb, n, old.v, gb, **attrs)
            a.orig = b.orig = old.orig
            del self.edges[old.id]
        return n

    @_edit
    def set_road(self, edge_id: int, lanes: Optional[int] = None, speed: Optional[float] = None,
                 capacity: Optional[float] = None, road: Optional[str] = None, both_directions: bool = True,
                 name: Optional[str] = None):
        """Change lanes, speed limit (km/h), capacity override (veh/h per direction) or class."""
        targets = self.segment_edges(edge_id) if both_directions else [self.edges[edge_id]]
        what = []
        for e in targets:
            if lanes is not None:
                e.lanes = max(1, int(lanes)); e.cap_override = None if capacity is None else e.cap_override
            if speed is not None:
                e.speed = float(speed)
            if capacity is not None:
                e.cap_override = float(capacity)
            if road is not None:
                if road not in ROAD_DEFAULTS:
                    raise UrbanSimError(f"Unknown road class {road}")
                e.road = road
            if name is not None:
                e.name = name
        for k, val in dict(lanes=lanes, speed=speed, capacity=capacity, road=road).items():
            if val is not None:
                what.append(f"{k}={val}")
        e0 = self.edges[edge_id]
        self._record(f"Changed '{e0.label}': {', '.join(what)}", "set_road", edge=edge_id,
                     lanes=lanes, speed=speed, capacity=capacity, road=road)

    @_edit
    def set_direction(self, edge_id: int, mode: str):
        """``'both'`` (two-way), ``'forward'`` (one-way along this edge) or ``'reverse'`` (one-way against it)."""
        if mode not in ("both", "forward", "reverse"):
            raise UrbanSimError("mode must be 'both', 'forward' or 'reverse'")
        e = self.edges[edge_id]
        tw = self.twin(edge_id)
        if mode == "both":
            if tw is None:
                t = self._make_edge(e.seg, e.v, e.u, e.geom[::-1].copy(), e.road, e.lanes, e.speed,
                                    link=e.link, bridge=e.bridge, tunnel=e.tunnel, layer=e.layer,
                                    roundabout=False, name=e.name, cap_override=e.cap_override, added=e.added)
        elif mode == "forward":
            if tw is not None:
                del self.edges[tw.id]
        else:  # reverse: keep only the opposite direction
            if tw is None:
                self._make_edge(e.seg, e.v, e.u, e.geom[::-1].copy(), e.road, e.lanes, e.speed, link=e.link,
                                bridge=e.bridge, tunnel=e.tunnel, layer=e.layer, name=e.name,
                                cap_override=e.cap_override, added=e.added)
            del self.edges[e.id]
        self._record(f"Direction of '{e.label}' set to {mode}", "set_direction", edge=edge_id, mode=mode)

    @_edit
    def set_intersection(self, node_id: int, control: str):
        """Set junction control: free, priority, signal, stop or roundabout."""
        if control not in CONTROLS:
            raise UrbanSimError(f"control must be one of {CONTROLS}")
        n = self.nodes[node_id]
        old, n.control = n.control, control
        self._record(f"Junction #{node_id}: {old} -> {control}", "set_intersection", node=node_id, control=control)

    # ------------------------------------------------------------------ building editing
    @_edit
    def add_building(self, x: float, y: float, width: float = 28.0, depth: float = 22.0, use: str = "commercial",
                     floors: Optional[float] = None, shape: str = "rect", angle: float = 0.0,
                     style: Optional[int] = None, name: str = "") -> int:
        """Add a building footprint centred on ``(x, y)``. Its use and size drive generated trips."""
        if use not in LAND_USES:
            raise UrbanSimError(f"use must be one of {LAND_USES}")
        rng = np.random.default_rng(self._ids["bld"] + 1)
        poly = shapes.place(shapes.make_shape(shape, width, depth, rng), x, y, angle)
        bid = self._new("bld")
        b = Building(bid, poly, use, float(floors or USE_FLOORS[use]), True,
                     0, name)
        self.buildings[bid] = b
        self._record(f"Added {use} building ({b.area:.0f} m2 x {b.floors:g} floors)", "add_building", building=bid)
        return bid

    @_edit
    def remove_building(self, building_id: int):
        b = self.buildings.pop(building_id)
        self._record(f"Removed {b.use} building ({b.area:.0f} m2)", "remove_building", building=building_id)

    @_edit
    def remove_buildings(self, ids: Iterable[int]) -> int:
        ids = [i for i in ids if i in self.buildings]
        for i in ids:
            del self.buildings[i]
        if ids:
            self._record(f"Removed {len(ids)} buildings", "remove_buildings", count=len(ids))
        return len(ids)

    @_edit
    def set_building(self, building_id: int, use: Optional[str] = None, floors: Optional[float] = None):
        b = copy.copy(self.buildings[building_id])
        if use:
            if use not in LAND_USES:
                raise UrbanSimError(f"use must be one of {LAND_USES}")
            b.use = use
        if floors:
            b.floors = float(floors)
        self.buildings[building_id] = b
        self._record(f"Building #{building_id}: use={b.use}, floors={b.floors:g}", "set_building", building=building_id)

    # ------------------------------------------------------------------ blank canvas and templates
    @classmethod
    def blank(cls, size: float = 1500.0, name: str = "Blank canvas", lat: float = 0.0, lon: float = 0.0) -> "City":
        """Empty square canvas (metres). Draw anything on it: a campus, a factory, a parking lot, a race track."""
        c = cls(name, geo.Projection(lat, lon))
        h = size / 2
        c.bounds = (-h, -h, h, h)
        c.meta["source"] = "blank"
        return c

    @classmethod
    def template(cls, kind: str = "grid", size: float = 1500.0, **kw) -> "City":
        """Ready-made layouts: grid, radial, roundabout, parking_lot, interchange, campus."""
        from .templates import make_template
        c = make_template(kind, size, **kw)
        for b in c.buildings.values():
            b.added = False  # the template is the starting point, not an edit
        for e in c.edges.values():
            e.added = False
        c.edit_log.clear()
        return c.finalize()

    # ------------------------------------------------------------------ layout editing
    def _pair(self, u, v, road, lanes=None, speed=None, oneway=False, **kw):
        a, b = self.nodes[u], self.nodes[v]
        g = np.array([[a.x, a.y], [b.x, b.y]])
        d = ROAD_DEFAULTS[road]
        seg = self._new("seg")
        kw.setdefault("added", True)
        out = [self._make_edge(seg, u, v, g, road, lanes or d["lanes"], speed or d["speed"], **kw).id]
        if not oneway:
            out.append(self._make_edge(seg, v, u, g[::-1].copy(), road, lanes or d["lanes"], speed or d["speed"], **kw).id)
        return out

    @_edit
    def move_node(self, node_id: int, x: float, y: float):
        """Drag a junction; the roads attached to it stretch with it."""
        n = self.nodes[node_id]
        n.x, n.y = float(x), float(y)
        for e in self.edges.values():
            if node_id in (e.u, e.v):
                g = e.geom.copy()
                if e.u == node_id:
                    g[0] = (x, y)
                if e.v == node_id:
                    g[-1] = (x, y)
                e.geom, e.length = g, max(geo.polyline_length(g), 1.0)
        self._record(f"Moved junction #{node_id}", "move_node", node=node_id)

    @_edit
    def move_building(self, building_id: int, dx: float, dy: float):
        b = copy.copy(self.buildings[building_id])
        b.poly = b.poly + np.array([dx, dy])
        b.__post_init__()
        self.buildings[building_id] = b
        self._record(f"Moved building #{building_id}", "move_building", building=building_id)

    @_edit
    def transform_building(self, building_id: int, scale: float = 1.0, angle: float = 0.0):
        """Scale (about its centre) and rotate (radians) a building footprint."""
        b = copy.copy(self.buildings[building_id])
        c = b.centroid.copy()
        b.poly = geo.rotate((b.poly - c) * scale, angle) + c
        b.__post_init__()
        self.buildings[building_id] = b
        self._record(f"Reshaped building #{building_id}", "transform_building", building=building_id)

    @_edit
    def add_polygon_building(self, points, use: str = "mixed", floors: Optional[float] = None, style: int = 0,
                             name: str = "") -> int:
        """Add a building with any footprint you draw."""
        poly = np.asarray(points, float)
        if len(poly) < 3:
            raise UrbanSimError("A footprint needs at least three points")
        if use not in LAND_USES:
            raise UrbanSimError(f"use must be one of {LAND_USES}")
        bid = self._new("bld")
        b = Building(bid, poly, use, float(floors or USE_FLOORS[use]), True, style, name)
        self.buildings[bid] = b
        self._record(f"Added {use} building ({b.area:.0f} m2)", "add_polygon_building", building=bid)
        return bid

    @_edit
    def add_area(self, kind: str, points):
        """Add land cover: water, park, wood, field or paved (parking, apron, plaza)."""
        if kind not in AREA_KINDS:
            raise UrbanSimError(f"kind must be one of {AREA_KINDS}")
        poly = np.asarray(points, float)
        if len(poly) < 3:
            raise UrbanSimError("An area needs at least three points")
        self.areas.append(Area(kind, poly))
        self._record(f"Added {kind} area ({abs(geo.polygon_area(poly)):.0f} m2)", "add_area")

    @_edit
    def remove_area_at(self, x: float, y: float) -> bool:
        for i in range(len(self.areas) - 1, -1, -1):
            if MPath(self.areas[i].poly).contains_point((x, y)):
                self._record(f"Removed {self.areas[i].kind} area", "remove_area")
                del self.areas[i]
                return True
        return False

    @_edit
    def clear_area(self, bbox=None, circle=None, roads: bool = True, buildings: bool = True, areas: bool = False):
        """Delete everything inside a box ``(x0, y0, x1, y1)`` or circle ``(x, y, r)``."""
        nr = nb = na = 0
        if roads:
            for eid in self.edges_in(bbox, circle):
                if eid in self.edges:
                    self.remove_road(eid); nr += 1
        if buildings:
            nb = self.remove_buildings(self.buildings_in(bbox, circle))
        if areas:
            keep = []
            for a in self.areas:
                c = geo.polygon_centroid(a.poly)
                inside = (bbox and bbox[0] <= c[0] <= bbox[2] and bbox[1] <= c[1] <= bbox[3]) or \
                         (circle and math.hypot(c[0] - circle[0], c[1] - circle[1]) <= circle[2])
                if inside:
                    na += 1
                else:
                    keep.append(a)
            self.areas = keep
        self._record(f"Cleared area: {nr} road segments, {nb} buildings, {na} land areas", "clear_area")

    @_edit
    def generate_grid(self, bbox, spacing: float = 120.0, road: str = "residential", jitter: float = 0.0,
                      major_every: int = 0, major_road: str = "secondary", seed: int = 0) -> int:
        """Fill a box with a street grid that connects to nearby existing junctions."""
        x0, y0, x1, y1 = bbox
        rng = np.random.default_rng(seed)
        xs, ys = np.arange(x0, x1 + 1e-6, spacing), np.arange(y0, y1 + 1e-6, spacing)
        ids = {}
        for i, x in enumerate(xs):
            for j, y in enumerate(ys):
                px, py = x + rng.uniform(-jitter, jitter), y + rng.uniform(-jitter, jitter)
                n, _ = self.nearest_node(px, py, spacing * 0.35)
                ids[i, j] = n if n is not None else self._add_node(px, py, "free")
        have = {(e.u, e.v) for e in self.edges.values()}
        made = 0
        for i in range(len(xs)):
            for j in range(len(ys)):
                for di, dj in ((1, 0), (0, 1)):
                    if i + di >= len(xs) or j + dj >= len(ys):
                        continue
                    u, v = ids[i, j], ids[i + di, j + dj]
                    if u == v or (u, v) in have:
                        continue
                    k = j if di else i
                    rd = major_road if major_every and k % major_every == 0 else road
                    made += len(self._pair(u, v, rd))
                    have.update({(u, v), (v, u)})
        self._auto_controls(only_nodes=set(ids.values()))
        self._record(f"Generated street grid ({made} road segments, {spacing:.0f} m spacing)", "generate_grid")
        return made

    def _nearest_segment(self, pts: np.ndarray):
        """Distance and direction (radians) of the closest road segment for each point."""
        a, b, _ = self._seg_arrays()
        n = len(pts)
        if len(a) == 0:
            return np.full(n, np.inf), np.zeros(n)
        dist, ang = np.empty(n), np.empty(n)
        ab = b - a
        L2 = np.maximum((ab ** 2).sum(1), 1e-9)
        for s in range(0, n, 128):
            P = pts[s:s + 128]
            t = np.clip(((P[:, None, :] - a[None]) * ab[None]).sum(2) / L2[None], 0, 1)
            foot = a[None] + ab[None] * t[..., None]
            d = np.hypot(*(foot - P[:, None, :]).transpose(2, 0, 1))
            k = d.argmin(1)
            dist[s:s + 128] = d[np.arange(len(P)), k]
            ang[s:s + 128] = np.arctan2(ab[k, 1], ab[k, 0])
        return dist, ang

    def _road_tree(self):
        """KD-tree of points sampled every 3 m along every road (used to keep buildings off roads)."""
        if "road_tree" not in self._cache:
            from scipy.spatial import cKDTree
            pts = []
            for e in self.edges.values():
                if e.tunnel:
                    continue
                g, cum = e.geom, geo.cumulative(e.geom)
                ss = np.arange(0, cum[-1], 3.0)
                pts.append(np.column_stack([np.interp(ss, cum, g[:, 0]), np.interp(ss, cum, g[:, 1])]))
            pts = np.vstack(pts) if pts else np.array([[1e9, 1e9]])
            self._cache["road_tree"] = cKDTree(pts)
        return self._cache["road_tree"]

    def _frontage_buildings(self, inside, density, zoning, rows, seed, min_rank, max_count, clearance=5.5):
        """Place buildings the way real streets are built: lots along both sides of every road, aligned to
        the street, terraced with small gaps, set back from the kerb, never on roads, water or other buildings.
        Returns a list of (polygon, use, floors)."""
        rng = np.random.default_rng(seed)
        cands, seen = [], set()
        for e in self.edges.values():
            if e.seg in seen:
                continue
            seen.add(e.seg)
            if e.elevated or e.tunnel or e.link or e.rank < min_rank or e.rank > RANK["primary"]:
                continue
            g = e.geom
            cum = geo.cumulative(g)
            L = cum[-1]
            if L < 16:
                continue
            half = min(ROAD_DEFAULTS[e.road]["width"] * 0.5, 5.0)
            for side in (1, -1):
                prev_depth = 0.0
                for row in range(rows):
                    s, row_depth = rng.uniform(3, 9), 0.0
                    while s < L - 5:
                        k = min(max(int(np.searchsorted(cum, s)) - 1, 0), len(g) - 2)
                        t = g[k + 1] - g[k]
                        t = t / max(np.hypot(*t), 1e-9)
                        p = np.array([np.interp(s, cum, g[:, 0]), np.interp(s, cum, g[:, 1])])
                        use, floors, (w0, w1), (d0, d1) = zoning(p[0], p[1], rng)
                        w = rng.uniform(w0, w1)
                        if s + w > L - 3:
                            break
                        if rng.random() > density or not inside(p[0], p[1]):
                            s += w * rng.uniform(0.7, 1.3)
                            continue
                        d = rng.uniform(d0, d1)
                        row_depth = max(row_depth, d)
                        nrm = np.array([-t[1], t[0]]) * side
                        off = half + rng.uniform(2.0, 4.0) + row * (0.5 * (d0 + d1) + 3.5) + d / 2
                        c = p + t * w / 2 + nrm * off
                        we = w * rng.uniform(0.9, 0.985)
                        shape = "rect"
                        r = rng.random()
                        if use in ("residential", "mixed") and we > 11 and d > 11 and r < 0.12:
                            shape = "L"
                        elif use in ("industrial", "civic", "commercial") and we > 24 and r < 0.12:
                            shape = "notch"
                        cands.append((c[0], c[1], we, d, math.atan2(t[1], t[0]), use, floors, shape))
                        s += w
                    prev_depth = row_depth
        if not cands:
            return []
        order = list(range(len(cands)))
        rng.shuffle(order)
        order.sort(key=lambda i: 0)  # keep road order: first rows win over second rows
        cx = np.array([c[0] for c in cands]); cy = np.array([c[1] for c in cands])
        w = np.array([c[2] for c in cands]); d = np.array([c[3] for c in cands]); an = np.array([c[4] for c in cands])
        cs, sn = np.cos(an), np.sin(an)
        ok = np.ones(len(cands), bool)
        tree = self._road_tree()
        for sx, sy in ((-1, -1), (1, -1), (1, 1), (-1, 1), (0, 0)):  # corners + centre must clear roads
            px = cx + sx * w / 2 * cs - sy * d / 2 * sn
            py = cy + sx * w / 2 * sn + sy * d / 2 * cs
            ok &= tree.query(np.column_stack([px, py]))[0] > clearance
            for a_ in self.areas:
                if a_.kind in ("water", "park", "wood", "paved"):
                    ok &= ~MPath(a_.poly).contains_points(np.column_stack([px, py]))
        if self.buildings:
            from scipy.spatial import cKDTree
            ids = list(self.buildings)
            cen = np.array([self.buildings[i].centroid for i in ids])
            rad = np.array([math.sqrt(self.buildings[i].area) / 2 for i in ids])
            dd, ii = cKDTree(cen).query(np.column_stack([cx, cy]), k=min(3, len(ids)))
            dd, ii = np.atleast_2d(dd.T).T if dd.ndim == 1 else dd, np.atleast_2d(ii.T).T if ii.ndim == 1 else ii
            ok &= (dd > (rad[ii] + np.minimum(w, d)[:, None] / 2) * 0.9).all(1)
        grid: dict = {}
        out = []

        def overlap(a, b):
            for (c0, s0) in ((a[4], a[5]), (b[4], b[5])):
                for ax_ in ((c0, s0), (-s0, c0)):
                    ra = a[2] * abs(ax_[0] * a[4] + ax_[1] * a[5]) + a[3] * abs(-ax_[0] * a[5] + ax_[1] * a[4])
                    rb = b[2] * abs(ax_[0] * b[4] + ax_[1] * b[5]) + b[3] * abs(-ax_[0] * b[5] + ax_[1] * b[4])
                    if abs((b[0] - a[0]) * ax_[0] + (b[1] - a[1]) * ax_[1]) > ra + rb + 0.15:
                        return False
            return True
        for i in range(len(cands)):
            if not ok[i] or len(out) >= max_count:
                continue
            r_ = (cx[i], cy[i], w[i] / 2, d[i] / 2, cs[i], sn[i])
            gx, gy = int(cx[i] // 60), int(cy[i] // 60)
            if any(overlap(r_, o) for dx in (-1, 0, 1) for dy in (-1, 0, 1) for o in grid.get((gx + dx, gy + dy), ())):
                continue
            grid.setdefault((gx, gy), []).append(r_)
            c = cands[i]
            poly = shapes.place(shapes.make_shape(c[7], c[2], c[3], rng), c[0], c[1], c[4])
            out.append((poly, c[5], c[6]))
        return out

    def _default_zoning(self, use, floors, size):
        uses = list(use) if isinstance(use, dict) else [use]
        wts = np.array([use[u] for u in uses], float) if isinstance(use, dict) else np.ones(1)

        def zoning(x, y, rng):
            u = uses[rng.choice(len(uses), p=wts / wts.sum())]
            return (u, float(rng.integers(floors[0], floors[1] + 1)), (size[0], size[1]),
                    (size[0] * 0.8, size[1] * 0.85))
        return zoning

    def _fill_buildings(self, bbox=None, polygon=None, density=0.8, use="mixed", floors=(2, 6), size=(10.0, 24.0),
                        seed=0, max_count=6000, rows=1, min_rank=1, zoning=None) -> int:
        poly = None if polygon is None else np.asarray(polygon, float)
        if bbox is None:
            bbox = (*poly.min(0), *poly.max(0))
        x0, y0, x1, y1 = bbox
        path = MPath(poly) if poly is not None else None
        inside = (lambda x, y: path.contains_point((x, y))) if path is not None else \
                 (lambda x, y: x0 <= x <= x1 and y0 <= y <= y1)
        zoning = zoning or self._default_zoning(use, floors, size)
        n = 0
        for pl, u, fl in self._frontage_buildings(inside, density, zoning, rows, seed, min_rank, max_count):
            bid = self._new("bld")
            self.buildings[bid] = Building(bid, pl, u, fl, True, 0)
            n += 1
        self._cache.clear()
        return n

    @_edit
    def fill_buildings(self, bbox=None, polygon=None, density: float = 0.8, use="mixed", floors=(2, 6),
                       size=(10.0, 24.0), seed: int = 0, max_count: int = 6000, rows: int = 1,
                       min_rank: int = 1, zoning=None, **_) -> int:
        """Populate a box or polygon with buildings built like a real street frontage: aligned to the road,
        terraced, set back from the kerb, avoiding roads, water and existing buildings.

        ``use`` is a land-use name or weights ``{"residential": 3, "retail": 1}``; ``size`` is the lot width
        range in metres; ``rows=2`` adds a second row behind the first; ``min_rank=0`` also lines service roads.
        ``zoning(x, y, rng) -> (use, floors, (w0, w1), (d0, d1))`` lets you vary the fabric across the map."""
        n = self._fill_buildings(bbox, polygon, density, use, floors, size, seed, max_count, rows, min_rank, zoning)
        self._record(f"Generated {n} buildings", "fill_buildings")
        return n

    # ------------------------------------------------------------------ custom demand, incidents, signals
    def _locate(self, p) -> dict:
        return dict(node=int(p)) if isinstance(p, (int, np.integer)) else dict(x=float(p[0]), y=float(p[1]))

    @_edit
    def add_zone(self, x: float, y: float, produces: float = 400.0, attracts: float = 400.0, name: str = ""):
        """A trip generator/attractor that is not a building: a stadium gate, factory shift, car park, port
        entrance, border crossing. Values are vehicles per hour and are *not* scaled by calibration."""
        z = dict(x=float(x), y=float(y), produces=float(produces), attracts=float(attracts),
                 name=name or f"Zone {len(self.custom['zones']) + 1}")
        self.custom["zones"].append(z)
        self._record(f"Added trip zone '{z['name']}' ({produces:.0f} out / {attracts:.0f} in veh/h)", "add_zone")

    @_edit
    def add_flow(self, origin, destination, vph: float = 300.0, name: str = ""):
        """A fixed flow between two points (``(x, y)`` or node ids), in vehicles per hour."""
        f = dict(origin=self._locate(origin), destination=self._locate(destination), vph=float(vph),
                 name=name or f"Flow {len(self.custom['flows']) + 1}")
        self.custom["flows"].append(f)
        self._record(f"Added flow '{f['name']}' {vph:.0f} veh/h", "add_flow")

    @_edit
    def remove_custom(self, kind: str, index: int):
        """Remove a custom 'zones', 'flows' or 'incidents' entry."""
        del self.custom[kind][index]
        self._record(f"Removed custom {kind[:-1]} #{index + 1}", "remove_custom")

    @_edit
    def add_incident(self, edge_id: int, start: float = 0.0, end: float = 600.0, speed_factor: float = 0.15,
                     capacity_factor: float = 0.35, both_directions: bool = False):
        """Crash, lane closure or roadworks. In the microsimulation vehicles crawl at ``speed_factor`` of the
        limit between ``start`` and ``end`` (seconds after warm-up); the assignment applies ``capacity_factor``."""
        ids = [e.id for e in self.segment_edges(edge_id)] if both_directions else [edge_id]
        for i in ids:
            self.custom["incidents"].append(dict(edge=i, start=float(start), end=float(end),
                                                 speed_factor=float(speed_factor),
                                                 capacity_factor=float(capacity_factor)))
        e = self.edges[edge_id]
        self._record(f"Incident on '{e.label}' ({start:.0f}-{end:.0f} s)", "add_incident")

    @_edit
    def set_signal(self, node_id: int, cycle: float = 60.0, split: float = 0.5):
        """Make a junction signalised with the given cycle length and east-west green share."""
        n = self.nodes[node_id]
        n.control, n.cycle, n.split = "signal", float(cycle), float(np.clip(split, 0.1, 0.9))
        self._record(f"Signal #{node_id}: {cycle:.0f} s cycle, {n.split:.0%} east-west", "set_signal")

    def set_sim(self, demand_mode: Optional[str] = None, vehicle_mix: Optional[dict] = None, profile=None):
        """``demand_mode``: 'auto' (buildings + custom) or 'custom' (only zones/flows you defined).
        ``vehicle_mix``: e.g. ``{"car": .8, "truck": .15, "bus": .05}``. ``profile``: demand multipliers over
        time, e.g. ``[0.4, 1.0, 1.6, 1.0]`` spread evenly over the run."""
        if demand_mode:
            if demand_mode not in ("auto", "custom"):
                raise UrbanSimError("demand_mode must be 'auto' or 'custom'")
            self.sim_opts["demand_mode"] = demand_mode
        if vehicle_mix:
            self.sim_opts["vehicle_mix"] = dict(vehicle_mix)
        if profile is not None:
            self.sim_opts["profile"] = list(profile) or None
        self._dirty()

    # ------------------------------------------------------------------ junction heuristics
    def _auto_controls(self, only_nodes: Optional[set] = None):
        """Derive control types for nodes marked 'auto' (or a given set) from the surrounding roads."""
        inc: dict[int, dict[int, Edge]] = {}
        for e in self.edges.values():
            for n in (e.u, e.v):
                if only_nodes is not None and n not in only_nodes:
                    continue
                inc.setdefault(n, {})[e.seg] = e
        for nid, segs in inc.items():
            node = self.nodes[nid]
            if only_nodes is None and node.control != "auto":
                continue
            if only_nodes is not None and node.control not in ("free", "auto"):
                continue
            tag = self.meta.get("node_tags", {}).get(nid)
            ranks = sorted((e.rank for e in segs.values()), reverse=True)
            if len(segs) < 3:
                node.control = "free"
            elif any(e.roundabout for e in segs.values()):
                node.control = "roundabout"
            elif ranks[0] >= RANK["trunk"] and ranks[1] >= RANK["trunk"]:
                node.control = "priority"  # motorway/trunk merges: ramps yield, never signals
            elif tag in ("signal", "stop", "roundabout"):
                node.control = tag
            elif sum(r >= RANK["secondary"] for r in ranks) >= 3:  # two major roads meet
                node.control = "signal"
            else:
                node.control = "priority"

    # ------------------------------------------------------------------ simulation shortcuts
    def assign(self, **kw):
        """Static traffic assignment (user equilibrium). See :func:`cityflow.assignment.assign`."""
        from .assignment import assign
        return assign(self, **kw)

    def simulate(self, engine: str = "builtin", **kw):
        """Microscopic simulation. ``engine='builtin'`` (IDM, pure Python) or ``'sumo'`` (optional)."""
        if engine == "sumo":
            from .sumo_bridge import run_sumo
            return run_sumo(self, **kw)
        from .micro import simulate
        return simulate(self, **kw)

    def save_video(self, path="simulation.mp4", **kw):
        """Render this scenario's microsimulation to .mp4/.webm/.gif. See :func:`cityflow.video.render_video`."""
        from .video import render_video
        return render_video(self, path, **kw)

    # ------------------------------------------------------------------ info
    def summary(self) -> dict:
        km = {}
        for e in self.edges.values():
            km[e.road] = km.get(e.road, 0.0) + e.length / 1000
        ctrl = {}
        for n in self.nodes.values():
            ctrl[n.control] = ctrl.get(n.control, 0) + 1
        uses = {}
        for b in self.buildings.values():
            uses[b.use] = uses.get(b.use, 0) + 1
        return dict(name=self.name, scenario=self.scenario, roads=len(self.edges),
                    lane_km_by_class={k: round(v, 1) for k, v in km.items()},
                    junctions=ctrl, buildings=len(self.buildings), building_uses=uses,
                    edits=len(self.edit_log), custom_zones=len(self.custom["zones"]),
                    custom_flows=len(self.custom["flows"]), incidents=len(self.custom["incidents"]))

    def __repr__(self):
        return (f"<City '{self.name}' scenario='{self.scenario}' edges={len(self.edges)} "
                f"nodes={len(self.nodes)} buildings={len(self.buildings)} edits={len(self.edit_log)}>")

    def latlon(self, x: float, y: float):
        lat, lon = self.projection.inverse(x, y)
        return float(lat), float(lon)

    # ------------------------------------------------------------------ persistence
    def to_dict(self) -> dict:
        r2 = lambda a: np.round(np.asarray(a), 2).tolist()
        return dict(
            version=1, name=self.name, scenario=self.scenario, parent=self.parent,
            projection=self.projection.to_dict(), bounds=list(self.bounds),
            demand_scale=self.demand_scale, demand_params=self.demand_params, meta={
                k: v for k, v in self.meta.items() if k != "node_tags"},
            nodes=[[n.id, round(n.x, 2), round(n.y, 2), n.control, n.cycle, n.split] for n in self.nodes.values()],
            edges=[dict(id=e.id, seg=e.seg, u=e.u, v=e.v, road=e.road, lanes=e.lanes, speed=e.speed,
                        link=e.link, bridge=e.bridge, tunnel=e.tunnel, layer=e.layer, rb=e.roundabout,
                        name=e.name, cap=e.cap_override, orig=e.orig, added=e.added, geom=r2(e.geom))
                   for e in self.edges.values()],
            buildings=[dict(id=b.id, poly=r2(b.poly), use=b.use, floors=b.floors, added=b.added,
                            style=b.style, name=b.name) for b in self.buildings.values()],
            areas=[dict(kind=a.kind, poly=r2(a.poly)) for a in self.areas],
            edit_log=self.edit_log, custom=self.custom, sim_opts=self.sim_opts)

    @classmethod
    def from_dict(cls, d: dict) -> "City":
        c = cls(d["name"], geo.Projection(**d["projection"]))
        c.scenario, c.parent = d.get("scenario", d["name"]), d.get("parent")
        c.bounds = tuple(d["bounds"])
        c.demand_scale, c.demand_params = d.get("demand_scale"), d.get("demand_params", c.demand_params)
        c.meta = d.get("meta", {})
        c.nodes = {n[0]: Node(*n) for n in d["nodes"]}
        for e in d["edges"]:
            c.edges[e["id"]] = Edge(id=e["id"], seg=e["seg"], u=e["u"], v=e["v"], road=e["road"],
                                    geom=np.array(e["geom"], float), lanes=e["lanes"], speed=e["speed"],
                                    link=e["link"], bridge=e["bridge"], tunnel=e["tunnel"], layer=e["layer"],
                                    roundabout=e.get("rb", False), name=e["name"], cap_override=e["cap"],
                                    orig=e["orig"], added=e["added"])
        for b in d["buildings"]:
            c.buildings[b["id"]] = Building(b["id"], np.array(b["poly"], float), b["use"], b["floors"],
                                            b["added"], b["style"], b.get("name", ""))
        c.areas = [Area(a["kind"], np.array(a["poly"], float)) for a in d["areas"]]
        c.edit_log = d.get("edit_log", [])
        c.custom = d.get("custom", c.custom)
        c.sim_opts = d.get("sim_opts", c.sim_opts)
        c._sync_ids()
        return c

    def save(self, path) -> Path:
        """Save the whole scenario (network, buildings, edit log) as gzip JSON."""
        p = Path(path)
        p.parent.mkdir(parents=True, exist_ok=True)
        with gzip.open(p, "wt", encoding="utf-8") as f:
            json.dump(self.to_dict(), f, separators=(",", ":"), default=lambda o: o.item() if hasattr(o, "item") else str(o))
        return p

    @classmethod
    def open(cls, path) -> "City":
        with gzip.open(path, "rt", encoding="utf-8") as f:
            return cls.from_dict(json.load(f))
