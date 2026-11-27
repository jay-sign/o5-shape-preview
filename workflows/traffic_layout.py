"""City traffic workflow: compare road-network layouts / fixes by user-equilibrium assignment."""

from __future__ import annotations

import json
from typing import Any, Callable

import numpy as np

from kernel.lab.traffic import grid_city, assign, Network
from ._lab import Session, PALETTE
from .base import BaseWorkflow, WorkflowContext


def _variants(base: Network, rows: int, cols: int) -> list[tuple[str, Network]]:
    idx = lambda r, c: r * cols + c
    mid = rows // 2
    out = [("Current layout", base)]
    a = base.fork()
    for c in range(cols - 1):
        a.set_lanes(idx(mid, c), idx(mid, c + 1), 3)
        a.set_lanes(idx(mid, c), idx(mid, c + 1), 3)
    out.append(("Widen central avenue (3 lanes)", a))
    b = base.fork()
    b.add_road(idx(0, 0), idx(rows - 1, cols - 1), speed_kmh=70, lanes=2, name="diagonal-bypass")
    out.append(("Add diagonal bypass", b))
    c_ = base.fork()
    for r in range(rows):
        for c in range(cols):
            if c + 1 < cols and (r + c) % 2 == 0:
                c_.set_lanes(idx(r, c), idx(r, c + 1), 2)
    out.append(("Upgrade alternate streets to 2 lanes", c_))
    d = base.fork()
    d.remove_road(idx(mid, mid), idx(mid, mid + 1))
    out.append(("Close one central link (pedestrianise)", d))
    return out


class TrafficLayoutWorkflow(BaseWorkflow):
    routing = 'Compare road layouts the user supplies as their own JSON network (static assignment only). For a place, template or invented layout use `run_city_whatif` or `design_layout`'

    @property
    def id(self) -> str:
        return "traffic_layout"

    @property
    def tool_name(self) -> str:
        return "run_traffic_comparison"

    @property
    def title(self) -> str:
        return "City Traffic Layout Comparison"

    @property
    def description(self) -> str:
        return (
            "Compare city road layouts or fixes by simulating traffic flow (static user equilibrium with BPR congestion, "
            "Frank-Wolfe). Reports total delay, congested links and bottlenecks per layout and recommends the best. "
            "Built-in synthetic grid city unless the user's network is supplied as JSON. Static traffic assignment."
        )

    @property
    def kind(self) -> str:
        return "fast_sim"

    def run(self, ctx: WorkflowContext, rows: int = 6, cols: int = 6, demand_scale: float = 6.0, seed: int = 0,
            layouts_json: str = "", **kw) -> dict[str, Any]:
        s = Session(ctx, self.id)
        if not (3 <= rows <= 14 and 3 <= cols <= 14):
            return s.finish("rows and cols must be between 3 and 14.", success=False)
        base = grid_city(rows, cols, demand_scale=demand_scale, seed=seed)
        variants = _variants(base, rows, cols)
        if layouts_json:
            try:
                spec = json.loads(layouts_json)
                variants = [variants[0]]
                for item in spec:
                    net = base.fork()
                    for op in item.get("ops", []):
                        if op["op"] == "lanes": net.set_lanes(op["u"], op["v"], int(op["lanes"]))
                        elif op["op"] == "remove": net.remove_road(op["u"], op["v"])
                        elif op["op"] == "add": net.add_road(op["u"], op["v"], op.get("speed_kmh", 50), op.get("lanes", 1), name=op.get("name", ""))
                    variants.append((item.get("name", "custom"), net))
            except (json.JSONDecodeError, KeyError, ValueError, IndexError) as exc:
                return s.finish(f"layouts_json invalid: {exc}. Expected [{{name, ops:[{{op:'lanes'|'remove'|'add', u, v, ...}}]}}].", success=False)
        s.phase("Traffic Assignment", f"{len(variants)} layouts on a {rows}x{cols} grid, {sum(base.demand.values()):.0f} veh/h")
        results = []
        for name, net in variants:
            s.check_cancel()
            a = assign(net)
            results.append({"name": name, **{k: a[k] for k in ("total_vehicle_hours", "delay_vehicle_hours", "avg_trip_time_min", "congested_edges", "gap", "iterations")},
                            "bottlenecks": a["bottlenecks"][:3], "flow": a["flow"], "vc": a["vc"], "net": net})
            s.record(name, {"layout": name}, "ue", {"rows": rows, "cols": cols, "demand_scale": demand_scale},
                     {k: results[-1][k] for k in ("total_vehicle_hours", "delay_vehicle_hours", "avg_trip_time_min", "congested_edges", "gap")}, seed=seed)
        ref = results[0]["delay_vehicle_hours"]
        ranked = sorted(results, key=lambda r: r["total_vehicle_hours"])
        best = ranked[0]
        unconverged = [r["name"] for r in results if r["gap"] is not None and r["gap"] > 1e-2]

        def draw(ax):
            ax.barh([r["name"] for r in ranked], [r["delay_vehicle_hours"] for r in ranked],
                    color=[PALETTE[2] if r is best else PALETTE[0] for r in ranked])
            ax.invert_yaxis()
        s.figure("traffic_delay_by_layout.png", draw, title="Total delay by layout", xlabel="Vehicle-hours of delay per hour")

        def draw_map(ax):
            net = best["net"]; vc = best["vc"]
            for e, v in zip(net.edges, vc):
                if e["u"] < e["v"]:
                    x = [net.coords[e["u"]][0], net.coords[e["v"]][0]]; y = [net.coords[e["u"]][1], net.coords[e["v"]][1]]
                    ax.plot(x, y, color=("#d94f70" if v > 1 else "#e8a13b" if v > .7 else "#2aa876"), lw=1 + 1.2 * e["lanes"], solid_capstyle="round")
            from matplotlib.lines import Line2D
            ax.legend(handles=[Line2D([0], [0], color=c, lw=3, label=t) for c, t in
                               (("#2aa876", "Flowing (under 70% of capacity)"), ("#e8a13b", "Busy (70-100%)"), ("#d94f70", "Over capacity (above 100%)"))],
                      loc="upper center", bbox_to_anchor=(0.5, -0.02), ncol=1, fontsize=9.5, frameon=False)
            ax.set_aspect("equal"); ax.set_xticks([]); ax.set_yticks([]); ax.grid(False)
            for side in ("left", "bottom"):
                ax.spines[side].set_visible(False)
        s.figure("traffic_congestion_map_best.png", draw_map, size=(7, 8), title=f"Congestion: {best['name']}", subtitle="Line width = number of lanes")
        s.save_table("traffic_layouts.md", ["Layout", "Total delay (veh-h)", "vs current", "Avg trip (min)", "Congested links", "Top bottleneck"],
                     [[r["name"], r["delay_vehicle_hours"], f"{100*(r['delay_vehicle_hours']-ref)/max(ref,1e-9):+.0f}%", r["avg_trip_time_min"], r["congested_edges"],
                       r["bottlenecks"][0]["edge"] if r["bottlenecks"] else "-"] for r in ranked], "Layouts ranked by total travel time")
        s.save_json("traffic_results.json", {"model": "static user equilibrium (Frank-Wolfe, BPR)", "layouts": [{k: v for k, v in r.items() if k not in ("flow", "vc", "net")} for r in results],
                                             "best": best["name"], "unconverged": unconverged})
        pct_diff = 100 * (best["delay_vehicle_hours"] - ref) / max(ref, 1e-9)
        s.headline([
            (str(best["name"]), "Best layout"),
            (f"{best['delay_vehicle_hours']:.0f} veh-h", f"Total delay ({pct_diff:+.0f}% vs ref)"),
            (f"{best['avg_trip_time_min']:.1f} min", "Mean trip time"),
        ])
        warn = f" Note: assignment had not fully converged for {', '.join(unconverged)}." if unconverged else ""
        return s.finish(f"Best layout: '{best['name']}' - delay {best['delay_vehicle_hours']:.0f} veh-h vs {ref:.0f} for the current layout "
                        f"({100*(best['delay_vehicle_hours']-ref)/max(ref,1e-9):+.0f}%).{warn}", best=best["name"])

    def as_tool(self, ctx: WorkflowContext) -> Callable:
        wf = self

        def run_traffic_comparison(rows: int = 6, cols: int = 6, demand_scale: float = 6.0, seed: int = 0, layouts_json: str = "") -> str:
            """Compare traffic performance of city road layouts and fixes (seconds to run).

            Args:
                rows: Grid rows of the synthetic city (3-14).
                cols: Grid columns of the synthetic city (3-14).
                demand_scale: Multiplier on trip demand (higher = more congestion).
                seed: Demand randomisation seed.
                layouts_json: Optional custom alternatives: JSON list of {name, ops:[{op:'lanes',u,v,lanes}|{op:'remove',u,v}|{op:'add',u,v,speed_kmh,lanes}]}
                    where u,v are node ids (row*cols+col). Omit to test a standard set of fixes.
            """
            return json.dumps(wf.run(ctx, rows=rows, cols=cols, demand_scale=demand_scale, seed=seed, layouts_json=layouts_json), indent=2)
        return run_traffic_comparison
