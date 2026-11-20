"""Shared constants: road classes, land-use rates, colour theme."""
from __future__ import annotations

ROAD_CLASSES = ("motorway", "trunk", "primary", "secondary", "tertiary", "residential", "service")
RANK = {c: i for i, c in enumerate(reversed(ROAD_CLASSES))}  # service=0 ... motorway=6

# speed km/h, lanes per direction, capacity veh/h/lane, drawn width (m, stylised)
ROAD_DEFAULTS = {
    "motorway":    dict(speed=100, lanes=3, cap=2000, width=15.0),
    "trunk":       dict(speed=80,  lanes=2, cap=1800, width=12.0),
    "primary":     dict(speed=60,  lanes=2, cap=1500, width=10.0),
    "secondary":   dict(speed=50,  lanes=1, cap=1200, width=8.0),
    "tertiary":    dict(speed=40,  lanes=1, cap=1000, width=6.5),
    "residential": dict(speed=30,  lanes=1, cap=800,  width=5.0),
    "service":     dict(speed=20,  lanes=1, cap=500,  width=3.2),
}

CONTROLS = ("free", "priority", "signal", "stop", "roundabout")
# capacity multiplier and free-flow delay (s) added to approaches ending at a node
JUNCTION = {
    "free":       dict(factor=1.00, delay=0.0),
    "priority":   dict(factor=1.00, delay=0.0),   # minor approaches handled separately
    "signal":     dict(factor=0.60, delay=8.0),
    "stop":       dict(factor=0.42, delay=6.0),
    "roundabout": dict(factor=0.75, delay=3.0),
}
MINOR_PRIORITY = dict(factor=0.50, delay=4.0)

LAND_USES = ("residential", "commercial", "retail", "office", "industrial", "civic", "mixed", "other")
# peak-hour person-trip rates per 100 m2 of floor area: (production, attraction)
USE_RATES = {
    "residential": (1.10, 0.15),
    "commercial":  (0.20, 1.20),
    "retail":      (0.25, 1.50),
    "office":      (0.10, 1.60),
    "industrial":  (0.10, 0.60),
    "civic":       (0.15, 1.00),
    "mixed":       (0.70, 0.70),
    "other":       (0.05, 0.10),
}
USE_FLOORS = {"residential": 3, "commercial": 3, "retail": 2, "office": 6,
              "industrial": 2, "civic": 3, "mixed": 4, "other": 2}

THEME = dict(
    bg="#0a0e13",
    water="#0f2230", park="#0e1f17", wood="#0b1a12", field="#10160f", paved="#141b21",
    building_lo="#363c44", building_hi="#7b838d", building_edge="#58606a",
    shadow="#05070a",
    road={"motorway": "#a3ecae", "trunk": "#82dc92", "primary": "#62c77a",
          "secondary": "#49ab65", "tertiary": "#388e52", "residential": "#2b7343",
          "service": "#205a34"},
    casing="#0a0e13", bridge_casing="#dff6e3", tunnel="#2f6a43",
    text="#cdd5dd", muted="#7d8794", accent="#f2b632", added="#f2b632", removed="#ff6b6b",
    select="#ffd166", good="#4fd18b", bad="#ff6b6b", nodata="#1f3a2a",
)
CONGESTION_COLORS = ["#2e8b57", "#8fd16a", "#f1d94a", "#f39c3d", "#e5484d", "#b5179e"]

AREA_KINDS = ("water", "park", "wood", "field", "paved")
