"""Scenario comparison: metric tables, per-road differences and delta maps."""
from __future__ import annotations

import numpy as np

# key, label, unit, lower_is_better (None = neutral)
ASSIGN_METRICS = [
    ("trips_per_hour", "Trips served", "veh/h", None),
    ("avg_speed_kmh", "Average speed", "km/h", False),
    ("avg_trip_time_min", "Average trip time", "min", True),
    ("total_delay_veh_h", "Total delay", "veh-h", True),
    ("delay_per_trip_min", "Delay per trip", "min", True),
    ("congestion_index", "Congestion index (1 = free flow)", "", True),
    ("vkt", "Vehicle-km travelled", "km", None),
    ("vht", "Vehicle-hours travelled", "h", True),
    ("pct_over_capacity", "Network over capacity", "% lane-km", True),
    ("pct_near_capacity", "Network above 85 % capacity", "% lane-km", True),
    ("max_vc", "Worst volume/capacity", "", True),
    ("unserved_trips", "Unreachable trips", "veh/h", True),
    ("road_km", "Road length", "km", None),
    ("buildings", "Buildings", "", None),
]
MICRO_METRICS = [
    ("throughput_per_hour", "Throughput", "veh/h", False),
    ("avg_speed_kmh", "Average speed", "km/h", False),
    ("mean_travel_time_min", "Mean trip time", "min", True),
    ("mean_delay_min", "Mean delay", "min", True),
    ("stopped_pct", "Time spent stopped", "%", True),
    ("vehicles_in_network", "Vehicles in network at end", "", True),
    ("vehicles_waiting_to_enter", "Vehicles unable to enter", "", True),
    ("max_entry_queue", "Peak entry queue", "", True),
    ("gridlock_removed", "Gridlocked vehicles removed", "", True),
]


class Comparison:
    """Compare a baseline against one or more modified scenarios (cities that have results)."""

    def __init__(self, base, *others, kind: str = "assignment"):
        if kind not in ("assignment", "micro"):
            raise ValueError("kind must be 'assignment' or 'micro'")
        self.kind, self.base, self.others = kind, base, list(others)
        for c in self.scenarios:
            if kind not in c.results:
                c.assign() if kind == "assignment" else c.simulate()

    @property
    def scenarios(self):
        return [self.base, *self.others]

    @property
    def spec(self):
        return ASSIGN_METRICS if self.kind == "assignment" else MICRO_METRICS

    def table(self) -> list[dict]:
        rows = []
        for key, label, unit, lower in self.spec:
            vals = [float(c.results[self.kind].metrics.get(key, np.nan)) for c in self.scenarios]
            b = vals[0]
            deltas = [v - b for v in vals]
            pct = [(d / b * 100 if abs(b) > 1e-9 else (0.0 if abs(d) < 1e-9 else np.inf)) for d in deltas]
            better = [None if lower is None or abs(d) < 1e-9 else (d < 0) == lower for d in deltas]
            rows.append(dict(key=key, label=label, unit=unit, values=vals, delta=deltas, pct=pct, better=better))
        return rows

    def summary(self) -> str:
        lines = [f"Baseline: {self.base.scenario}"]
        for i, c in enumerate(self.others, 1):
            lines.append(f"\n{c.scenario} vs {self.base.scenario}")
            for e in c.edit_log[len(self.base.edit_log):]:
                lines.append(f"  edit: {e['text']}")
            for r in self.table():
                if r["key"] in ("avg_speed_kmh", "avg_trip_time_min", "total_delay_veh_h", "pct_over_capacity",
                                "mean_travel_time_min", "throughput_per_hour", "stopped_pct"):
                    p = r["pct"][i]
                    lines.append(f"  {r['label']}: {r['values'][0]:.1f} -> {r['values'][i]:.1f} {r['unit']}"
                                 f" ({p:+.1f} %)" if np.isfinite(p) else f"  {r['label']}: n/a")
        return "\n".join(lines)

    def edge_changes(self, other, field: str = "flow", top: int = 10) -> dict:
        """Roads with the largest increase / decrease in ``field`` (matched through ``Edge.orig``)."""
        rb = self.base.results[self.kind].edge_values(field)
        ro = other.results[self.kind].edge_values(field)
        bo = {self.base.edges[i].orig: v for i, v in rb.items() if i in self.base.edges}
        diffs = []
        for i, v in ro.items():
            e = other.edges[i]
            diffs.append((v - bo.get(e.orig, 0.0), i, e.label, e.road))
        diffs.sort()
        fmt = lambda t: dict(edge=t[1], name=t[2], road=t[3], change=round(t[0], 1))
        removed = [dict(edge=i, name=e.label, road=e.road) for i, e in self.base.edges.items()
                   if e.orig not in {x.orig for x in other.edges.values()}]
        return dict(decrease=[fmt(t) for t in diffs[:top]], increase=[fmt(t) for t in diffs[::-1][:top]],
                    removed_roads=removed[:50])

    def to_dict(self) -> dict:
        return dict(kind=self.kind, scenarios=[c.scenario for c in self.scenarios], table=self.table(),
                    edits={c.scenario: [e["text"] for e in c.edit_log] for c in self.scenarios})

    def save_report(self, path, **kw):
        from .report import build_report
        return build_report(self, path, **kw)


def compare(base, *others, kind: str = "assignment") -> Comparison:
    """``compare(baseline, variant_a, variant_b)`` -> :class:`Comparison`."""
    return Comparison(base, *others, kind=kind)
