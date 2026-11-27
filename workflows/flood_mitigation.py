"""Flood protection workflow: test levee / drainage / barrier layouts on a heightmap shallow-water solver."""

from __future__ import annotations

import json
from typing import Any, Callable

import numpy as np

from kernel.lab.flood import make_valley_terrain, simulate, damage_metrics
from ._lab import Session, PALETTE
from .base import BaseWorkflow, WorkflowContext


def _layouts(t: dict) -> list[dict]:
    """Candidate defences expressed as (name, barrier height map, drain mask)."""
    z, village = t["z"], t["village"]
    ny, nx = z.shape
    rows, cols = np.where(village)
    r0, r1, c0, c1 = rows.min(), rows.max(), cols.min(), cols.max()
    zeros = np.zeros_like(z)

    def wall(r_a, r_b, c_a, c_b, h):
        b = zeros.copy(); b[max(r_a, 0):r_b + 1, max(c_a, 0):c_b + 1] = h; return b
    ring = zeros.copy()
    ring += wall(r0 - 3, r0 - 2, c0 - 3, c1 + 3, 2.5) + wall(r1 + 2, r1 + 3, c0 - 3, c1 + 3, 2.5)
    ring += wall(r0 - 3, r1 + 3, c0 - 3, c0 - 2, 2.5) + wall(r0 - 3, r1 + 3, c1 + 2, c1 + 3, 2.5)
    drain = np.zeros_like(z, bool); drain[r0:r1 + 1, c1 - 4:c1 + 1] = True
    return [
        {"name": "Do nothing", "barriers": zeros, "drain": None},
        {"name": "Riverside levee (2.5 m)", "barriers": wall(r0 - 6, r0 - 5, c0 - 6, c1 + 6, 2.5), "drain": None},
        {"name": "Full ring wall", "barriers": ring, "drain": None},
        {"name": "Ring wall + pumps", "barriers": ring, "drain": drain},
        {"name": "Drainage channel only", "barriers": zeros, "drain": drain},
    ]


class FloodMitigationWorkflow(BaseWorkflow):
    routing = 'Flood, levees, drainage'   # one line telling the main agent when to pick this workflow

    @property
    def id(self) -> str:
        return "flood_mitigation"

    @property
    def tool_name(self) -> str:
        return "run_flood_mitigation"

    @property
    def title(self) -> str:
        return "Flood Mitigation Planner"

    @property
    def description(self) -> str:
        return (
            "Simulate a river flood over terrain with a village and compare defence layouts (levees, ring walls, "
            "drainage/pumps). 2D shallow-water model for inundation, routing and barrier overtopping; "
            "Uses a built-in valley terrain unless "
            "a heightmap is supplied. Ask the user for inflow and duration if unspecified before calling."
        )

    @property
    def kind(self) -> str:
        return "fast_sim"

    def run(self, ctx: WorkflowContext, inflow_m3s: float = 600.0, duration_h: float = 1.0, rain_mm_h: float = 0.0,
            manning: float = 0.04, seed: int = 0, **kw) -> dict[str, Any]:
        s = Session(ctx, self.id)
        problems = []
        if not 0 < inflow_m3s <= 50_000:
            problems.append("inflow_m3s must be in (0, 50000]")
        if not 0 < duration_h <= 48:
            problems.append("duration_h must be in (0, 48]")
        if not 0 <= rain_mm_h <= 500:
            problems.append("rain_mm_h must be in [0, 500]")
        if not 0.01 <= manning <= 0.3:
            problems.append("manning must be in [0.01, 0.3] (0.03 smooth ... 0.1 dense vegetation)")
        if problems:
            return s.finish("Not run: " + "; ".join(problems) + ".", success=False)
        terr = make_valley_terrain(seed=seed)
        dx, z, village = terr["dx"], terr["z"], terr["village"]
        dur = duration_h * 3600.0
        s.phase("Flood Scenarios", f"{inflow_m3s:.0f} m3/s for {duration_h:g} h over a {z.shape[1]*dx/1000:.1f} km valley")
        rows, depth_maps = [], {}
        for lay in _layouts(terr):
            s.check_cancel()
            res = simulate(z, dx, inflow_m3s, dur, terr["source"], rain_mm_h=rain_mm_h, manning=manning,
                           barriers=lay["barriers"], drain_mask=lay["drain"], drain_rate_ms=2e-4)
            m = damage_metrics(res, village, dx)
            # mass-balance sanity check: water stored cannot exceed water supplied
            stored = float(res.final_depth.sum() * dx * dx)
            sane = stored <= res.volume_in * 1.05 + rain_mm_h / 1000 * z.size * dx * dx * duration_h * 1.05 and np.isfinite(res.max_depth).all()
            rows.append({"name": lay["name"], **m, "mass_balance_ok": bool(sane), "cost_units": float(lay["barriers"].sum() / 2.5 * 0.2 + (30 if lay["drain"] is not None else 0))})
            depth_maps[lay["name"]] = res.max_depth
            s.record(lay["name"], {"layout": lay["name"]}, "flood", {"inflow_m3s": inflow_m3s, "duration_h": duration_h, "rain_mm_h": rain_mm_h},
                     {**m, "mass_ok": float(sane)}, seed=seed)
        rows_sorted = sorted(rows, key=lambda r: (r["damage_index"], r["cost_units"]))
        best = rows_sorted[0]

        def draw(ax):
            names = [r["name"] for r in rows]
            ax.barh(names, [100 * r["flooded_fraction"] for r in rows], color=[PALETTE[0] if r["name"] != best["name"] else PALETTE[2] for r in rows])
            ax.invert_yaxis()
        s.figure("flood_layout_comparison.png", draw, title="Village area flooded by layout", xlabel="% of village flooded (>10 cm)")

        def draw_map(ax):
            im = ax.imshow(depth_maps[best["name"]], cmap="Blues", origin="lower", vmin=0, vmax=max(1.0, float(depth_maps[best["name"]].max())))
            ax.contour(village.astype(float), levels=[0.5], colors="#d94f70", linewidths=1.5)
            from matplotlib.lines import Line2D
            ax.legend(handles=[Line2D([0], [0], color="#d94f70", lw=2, label="Village")], loc="upper left", fontsize=10, frameon=True, facecolor="white", edgecolor="none")
            cbar = ax.figure.colorbar(im, ax=ax, fraction=0.04, pad=0.02)
            cbar.set_label("Maximum water depth (m)"); cbar.outline.set_visible(False)
            ax.set_xticks([]); ax.set_yticks([]); ax.grid(False)
            for side in ("left", "bottom"):
                ax.spines[side].set_visible(False)
        s.figure("flood_depth_map_best.png", draw_map, size=(9, 5.5), title=f"Maximum depth: {best['name']}")
        s.save_table("flood_layouts.md", ["Layout", "Village flooded", "Max depth (m)", "Damage index", "Rel. cost", "Mass balance"],
                     [[r["name"], f"{100*r['flooded_fraction']:.0f}%", r["max_depth_m"], r["damage_index"], r["cost_units"], "ok" if r["mass_balance_ok"] else "CHECK"] for r in rows_sorted],
                     "Defences ranked by damage (lowest first)")
        s.save_json("flood_results.json", {"inflow_m3s": inflow_m3s, "duration_h": duration_h, "layouts": rows, "best": best["name"],
                                           "model": "2D local-inertial shallow water"})
        worse = [r["name"] for r in rows if r["damage_index"] > rows[0]["damage_index"] * 1.05]
        note = f" Warning: {', '.join(worse)} made flooding worse than doing nothing (water is trapped behind walls)." if worse else ""
        s.headline([(f"{100*best['flooded_fraction']:.0f}%", f"flooded with {best['name']}"),
                    (f"{best['max_depth_m']:.2f} m", "peak depth (best)"),
                    (f"{100*rows[0]['flooded_fraction']:.0f}%", "flooded (do nothing)")])
        return s.finish(f"Best layout: '{best['name']}' (village flooded {100*best['flooded_fraction']:.0f}%, max depth {best['max_depth_m']:.2f} m; "
                        f"doing nothing: {100*rows[0]['flooded_fraction']:.0f}%).{note}", best=best["name"], layouts=rows)

    def as_tool(self, ctx: WorkflowContext) -> Callable:
        wf = self

        def run_flood_mitigation(inflow_m3s: float = 600.0, duration_h: float = 1.0, rain_mm_h: float = 0.0,
                                 manning: float = 0.04, seed: int = 0) -> str:
            """Compare flood defence layouts for a village in a river valley (2D shallow-water model, seconds to run).

            Args:
                inflow_m3s: River inflow in cubic metres per second (flood peak).
                duration_h: How long the inflow lasts, in hours.
                rain_mm_h: Optional rainfall intensity in mm/hour over the whole domain.
                manning: Surface roughness coefficient (0.03 smooth ... 0.1 dense vegetation).
                seed: Terrain noise seed.
            """
            return json.dumps(wf.run(ctx, inflow_m3s=inflow_m3s, duration_h=duration_h, rain_mm_h=rain_mm_h, manning=manning, seed=seed), indent=2)
        return run_flood_mitigation
