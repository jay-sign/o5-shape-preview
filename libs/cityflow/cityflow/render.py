"""Flat, minimalist 2D rendering: dark ground, muted varied building shapes, green roads.

Road classes differ by width and tone; bridges/flyovers get a pale casing and a soft shadow, tunnels are
dashed. Traffic modes recolour the same roads from green (free flow) to magenta (jammed).
"""
from __future__ import annotations

import io
import math
import shutil
import subprocess
from pathlib import Path

import numpy as np
from matplotlib.collections import LineCollection, PolyCollection
from matplotlib.path import Path as MPath
from matplotlib.colors import LinearSegmentedColormap, to_rgba
from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.figure import Figure

from . import geo
from .config import CONGESTION_COLORS, ROAD_CLASSES, ROAD_DEFAULTS, THEME
from .shapes import styled

CMAP = LinearSegmentedColormap.from_list("congestion", CONGESTION_COLORS)
DIV = LinearSegmentedColormap.from_list("delta", ["#4aa3ff", "#2a3340", "#ff5d73"])
MODES = {"style": "Road classes", "vc": "Volume / capacity", "speed": "Speed vs free flow",
         "flow": "Traffic volume", "delay": "Delay per vehicle", "density": "Density", "delta": "Change vs baseline"}


def _lerp(c1, c2, t):
    a, b = np.array(to_rgba(c1)), np.array(to_rgba(c2))
    return a + (b - a) * np.clip(t, 0, 1)[..., None]


def _wall_tone(floors: float, jitter: float, lo, hi, k: float):
    """Muted grey that lightens very gently with height. No per-use colours: the map stays calm."""
    t = np.clip(np.sqrt(min(floors * 3.2, 90.0) / 90.0) * 0.8 + jitter, 0, 1)
    c = lo + (hi - lo) * t
    c = c.copy(); c[:3] *= k
    return c


class CityRenderer:
    """Flat, minimal rendering. Buildings are drawn with their exact footprints (real map shapes are never
    smoothed or invented), roads form a clean green hierarchy, and all text lives in margins around the map."""

    def __init__(self, city, theme=None):
        self.city, self.th = city, dict(THEME, **(theme or {}))
        self.ppm = 0.3

    # ------------------------------------------------------------------ road geometry and colour
    def _road_edges(self, directional: bool):
        out, seen = [], set()
        for e in self.city.edges.values():
            if not directional:
                if e.seg in seen:
                    continue
                seen.add(e.seg)
            g = e.geom
            if directional and self.city.twin(e.id) is not None:
                g = geo.offset_polyline(g, max(1.8, ROAD_DEFAULTS[e.road]["width"] * 0.27))
            out.append((e, g))
        return out

    def _field(self, mode, result):
        name = {"vc": "vc", "speed": "speed_ratio", "flow": "flow", "delay": "delay", "density": "density"}[mode]
        try:
            return result.edge_values(name)
        except KeyError:
            return {}

    def _colors(self, mode, edges, result, baseline):
        th = self.th
        if mode == "style" or result is None:
            return [to_rgba(th["road"][e.road]) for e, _ in edges]
        if mode == "delta":
            d, borig = {}, {}
            if baseline is not None:
                rb = baseline.results.get("assignment") or baseline.results.get("micro")
                if rb:
                    borig = {baseline.edges[i].orig: v for i, v in self._field("flow", rb).items() if i in baseline.edges}
                cur = self._field("flow", result)
                d = {e.id: cur.get(e.id, 0.0) - borig.get(e.orig, 0.0) for e, _ in edges}
            lim = max(np.percentile(np.abs(list(d.values())), 98), 1.0) if d else 1.0
            return [to_rgba(th["added"]) if e.added else DIV(0.5 + 0.5 * np.clip(d.get(e.id, 0) / lim, -1, 1))
                    for e, _ in edges]
        vals = self._field(mode, result)
        mx = max(max(vals.values(), default=1.0), 1e-9) if mode in ("flow", "density") else 1.0
        cols = []
        for e, _ in edges:
            v = vals.get(e.id)
            if v is None or (mode == "flow" and v < 1):
                cols.append(to_rgba(th["nodata"])); continue
            u = {"vc": v / 1.4, "speed": 1 - v, "delay": v / 90.0, "flow": v / mx, "density": v / 60.0}[mode]
            cols.append(CMAP(float(np.clip(u, 0, 1))))
        return cols

    # ------------------------------------------------------------------ main drawing
    def draw(self, ax, mode: str = "style", result=None, baseline=None, buildings: bool = True, extent=None,
             title: str | None = None, bottlenecks: int = 0, legend: bool = True, selected=None,
             details: bool = True, subtitle: str | None = None, region=None):
        th, city = self.th, self.city
        ax.clear()
        ax.set_facecolor(th["bg"]); ax.set_aspect("equal"); ax.set_axis_off()
        self._ax, self.mode, self.result, self.details = ax, mode, result, details
        self._lod = {"fine": []}
        self._scaled = []
        self._draw_areas(ax)
        self.bld_artists = []
        if buildings and city.buildings:
            self._draw_buildings(ax, mode != "style")
        directional = mode != "style" and result is not None
        edges = self._road_edges(directional)
        colors = self._colors(mode, edges, result, baseline)
        self._draw_roads(ax, edges, colors)
        self._draw_nodes(ax, edges, colors)
        self._draw_custom(ax)
        if bottlenecks and result is not None and hasattr(result, "top_bottlenecks"):
            for b in result.top_bottlenecks(bottlenecks):
                e = city.edges.get(b["edge"])
                if e is not None:
                    m = e.geom[len(e.geom) // 2]
                    ax.scatter([m[0]], [m[1]], s=150, facecolors="none", edgecolors=th["bad"], linewidths=1.4, zorder=12)
        self.veh = ax.scatter([0], [0], c=[0.0], s=6, zorder=11, cmap=CMAP, vmin=0, vmax=1, linewidths=0)
        self.veh.set_offsets(np.zeros((0, 2)))
        self.sel = LineCollection([], colors=th["select"], zorder=13, capstyle="round")
        self.selb = PolyCollection([], facecolors="none", edgecolors=th["select"], linewidths=2, zorder=13)
        self.seln = ax.scatter([], [], s=140, facecolors="none", edgecolors=th["select"], linewidths=2, zorder=14)
        ax.add_collection(self.sel); ax.add_collection(self.selb)
        if selected:
            self.select(edges=selected)
        if region:
            from matplotlib.patches import Rectangle
            x0, y0, x1, y1 = region
            ax.add_patch(Rectangle((x0, y0), x1 - x0, y1 - y0, fill=True, fc=to_rgba(th["select"], 0.07),
                                   ec=th["select"], ls="--", lw=1.2, zorder=15))
        x0, y0, x1, y1 = extent or city.bounds
        ax.set_xlim(x0, x1); ax.set_ylim(y0, y1)
        self._layout(ax, title, subtitle, mode, result, legend)
        self.rescale(ax)
        return ax

    # ---- text lives in its own margins: a header above the map and a legend strip below it
    def _layout(self, ax, title, subtitle, mode, result, legend):
        th, fig = self.th, ax.figure
        for a in getattr(fig, "_us_art", []):
            try:
                a.remove()
            except Exception:
                pass
        fig._us_art = art = []
        ax.set_position([0.012, 0.075, 0.976, 0.855])
        if title:
            art.append(fig.text(0.022, 0.972, title, color=th["text"], fontsize=13, fontweight="semibold", va="top"))
        if subtitle:
            art.append(fig.text(0.022, 0.943, subtitle, color=th["muted"], fontsize=9, va="top"))
        if not legend:
            return
        try:
            rend = fig.canvas.get_renderer()
        except Exception:
            rend = None
        W = fig.get_figwidth() * fig.dpi

        def label(x, txt):
            t = fig.text(x, 0.032, txt, color=th["muted"], fontsize=8, va="center")
            art.append(t)
            w = (t.get_window_extent(rend).width / W) if rend is not None else 0.06
            return w
        from matplotlib.lines import Line2D
        if mode == "style" or result is None:
            x = 0.022
            items = [("residential", th["road"]["residential"], 1.0), ("tertiary", th["road"]["tertiary"], 1.5),
                     ("secondary", th["road"]["secondary"], 2.0), ("primary", th["road"]["primary"], 2.6),
                     ("motorway", th["road"]["motorway"], 3.4)]
            for name, col, lw in items:
                art.append(fig.add_artist(Line2D([x, x + 0.022], [0.032, 0.032], color=col, lw=lw,
                                                 solid_capstyle="round", transform=fig.transFigure)))
                x += 0.028 + label(x + 0.028, name) + 0.02
            art.append(fig.add_artist(Line2D([x, x + 0.022], [0.032, 0.032], color=th["bridge_casing"], lw=3.6,
                                             transform=fig.transFigure)))
            art.append(fig.add_artist(Line2D([x, x + 0.022], [0.032, 0.032], color=th["road"]["primary"], lw=1.8,
                                             transform=fig.transFigure)))
            label(x + 0.028, "bridge / flyover")
            return
        cax = fig.add_axes([0.022, 0.026, 0.16, 0.011])
        art.append(cax)
        cax.imshow(np.linspace(0, 1, 128)[None, :], aspect="auto", cmap=DIV if mode == "delta" else CMAP)
        cax.set_xticks([]); cax.set_yticks([])
        for sp in cax.spines.values():
            sp.set_visible(False)
        lab = {"vc": ("0", "1.4 v/c"), "speed": ("free flow", "stopped"), "flow": ("0", "max veh/h"),
               "delay": ("0", "90 s"), "density": ("0", "60 veh/km"), "delta": ("less traffic", "more traffic")}[mode]
        art.append(fig.text(0.19, 0.032, lab[0] + "  to  " + lab[1], color=th["muted"], fontsize=8, va="center"))

    def _draw_areas(self, ax):
        th = self.th
        for a in self.city.areas:
            ax.fill(a.poly[:, 0], a.poly[:, 1], color=th.get(a.kind, th["park"]), lw=0, zorder=1)

    def _draw_buildings(self, ax, dim):
        th = self.th
        bs = list(self.city.buildings.values())
        lo, hi = np.array(to_rgba(th["building_lo"])), np.array(to_rgba(th["building_hi"]))
        k = 0.72 if dim else 1.0
        polys = [b.poly for b in bs]  # exact footprints
        fills = [_wall_tone(b.floors, ((b.id * 2654435761) % 1000) / 1000 * 0.1, lo, hi, k) for b in bs]
        edge = [to_rgba(th["added"]) if b.added else to_rgba(th["building_edge"], 0.8) for b in bs]
        off = np.array([-1.0, -1.4])
        shadow = PolyCollection([p + off * min(b.height / 9.0, 3.2) for p, b in zip(polys, bs)],
                                facecolors=th["shadow"], edgecolors="none", alpha=0.38, zorder=2)
        body = PolyCollection(polys, facecolors=fills, edgecolors=edge, linewidths=0.4, zorder=3)
        ax.add_collection(shadow); ax.add_collection(body)
        self.bld_artists = [shadow, body]

    def _draw_roads(self, ax, edges, colors):
        th = self.th
        self._groups = []
        self._edge_color = {e.id: c for (e, _), c in zip(edges, colors)}
        order = {"tunnel": 4.0, "ground": 5.0, "bridge": 7.0}
        buckets: dict = {}
        for (e, g), c in zip(edges, colors):
            kind = "tunnel" if (e.tunnel or e.layer < 0) else "bridge" if e.elevated else "ground"
            buckets.setdefault((kind, max(e.layer, 0), e.rank), []).append((e, g, c))
        for (kind, layer, rank), items in sorted(buckets.items(), key=lambda kv: (order[kv[0][0]], kv[0][1], kv[0][2])):
            z = order[kind] + layer * 0.5 + rank * 0.02
            wm = np.array([ROAD_DEFAULTS[e.road]["width"] * (0.65 if e.link else 1.0) for e, _, _ in items])
            segs = [g for _, g, _ in items]
            grp = dict(kind=kind, wm=wm)
            if kind == "bridge":
                grp["shadow"] = LineCollection([s_ + np.array([-2.5, -3.2]) for s_ in segs], colors=th["shadow"],
                                               alpha=0.55, zorder=z - 0.2, capstyle="butt")
                ax.add_collection(grp["shadow"])
                cas = to_rgba(th["bridge_casing"], 0.7)
            else:
                cas = to_rgba(th["bg"] if kind == "tunnel" else th["casing"])
            grp["casing"] = LineCollection(segs, colors=[cas] * len(segs), zorder=z, capstyle="round", joinstyle="round")
            fill = [to_rgba(th["tunnel"], 0.8) if kind == "tunnel" else c for _, _, c in items]
            grp["fill"] = LineCollection(segs, colors=fill, zorder=z + 0.01, capstyle="round", joinstyle="round",
                                         linestyles="--" if kind == "tunnel" else "solid")
            ax.add_collection(grp["casing"]); ax.add_collection(grp["fill"])
            self._groups.append(grp)

    def _draw_nodes(self, ax, edges, colors):
        th, city = self.th, self.city
        best: dict = {}
        cnt: dict = {}
        for e in city.edges.values():
            if e.elevated:
                continue
            for n in (e.u, e.v):
                cnt.setdefault(n, set()).add(e.seg)
                if n not in best or e.rank > best[n].rank:
                    best[n] = e
        ids = [n for n, s_ in cnt.items() if len(s_) >= 3]
        if ids:  # smooth junction discs so crossings read as one clean shape
            xy = np.array([[city.nodes[n].x, city.nodes[n].y] for n in ids])
            wm = np.array([ROAD_DEFAULTS[best[n].road]["width"] * (0.65 if best[n].link else 1.0) for n in ids])
            cols = [self._edge_color.get(best[n].id, to_rgba(th["road"][best[n].road])) for n in ids]
            fs = ax.scatter(xy[:, 0], xy[:, 1], s=4, c=cols, linewidths=0, zorder=8.6)
            self._scaled.append((fs, wm * 0.98))
        marks = [("signal", "#f2b632", 4.2), ("stop", "#ff6b6b", 3.8)]
        for ctl, col, d in marks:
            pts = [(n.x, n.y) for n in city.nodes.values() if n.control == ctl and n.id in cnt and len(cnt[n.id]) >= 3]
            if pts and self.details:
                xy = np.array(pts)
                sc = ax.scatter(xy[:, 0], xy[:, 1], s=4, c=col, edgecolors="#0a0e13", linewidths=0.5, zorder=9.2)
                self._scaled.append((sc, np.full(len(xy), d))); self._lod["fine"].append(sc)
        rb = [(n.x, n.y) for n in city.nodes.values() if n.control == "roundabout" and n.id in cnt]
        if rb:
            xy = np.array(rb)
            ring = ax.scatter(xy[:, 0], xy[:, 1], s=4, facecolors=th["bg"], edgecolors=th["road"]["tertiary"],
                              linewidths=1.2, zorder=8.7)
            self._scaled.append((ring, np.full(len(xy), 16.0)))

    def _draw_custom(self, ax):
        import matplotlib.patheffects as pe
        th, c = self.th, self.city
        halo = [pe.withStroke(linewidth=3, foreground=th["bg"])]
        for z in c.custom["zones"]:
            ax.scatter([z["x"]], [z["y"]], s=110, marker="D", facecolors=to_rgba(th["accent"], 0.3),
                       edgecolors=th["accent"], linewidths=1.5, zorder=12)
            ax.annotate(z["name"], (z["x"], z["y"]), xytext=(0, 11), textcoords="offset points", color=th["accent"],
                        fontsize=8, ha="center", zorder=12, path_effects=halo)
        for f in c.custom["flows"]:
            pts = []
            for loc in (f["origin"], f["destination"]):
                if "node" in loc:
                    n = c.nodes.get(loc["node"])
                    pts.append((n.x, n.y) if n else None)
                else:
                    pts.append((loc["x"], loc["y"]))
            if all(pts):
                ax.annotate("", xy=pts[1], xytext=pts[0], zorder=12, arrowprops=dict(
                    arrowstyle="-|>", color=th["accent"], lw=1.3, ls="--", alpha=0.85, shrinkA=4, shrinkB=4))
        for inc in c.custom["incidents"]:
            e = c.edges.get(inc["edge"])
            if e is not None:
                m = e.geom[len(e.geom) // 2]
                ax.scatter([m[0]], [m[1]], s=110, marker="X", c=th["bad"], edgecolors=th["bg"], linewidths=0.8, zorder=12)

    # ------------------------------------------------------------------ interaction helpers
    def select(self, edges=None, building=None, node=None):
        c = self.city
        self.sel.set_segments([c.edges[i].geom for i in (edges or []) if i in c.edges])
        self.selb.set_verts([c.buildings[building].poly] if building in c.buildings else [])
        self.seln.set_offsets([[c.nodes[node].x, c.nodes[node].y]] if node in c.nodes else np.zeros((0, 2)))
        self.rescale(self._ax)

    def rescale(self, ax):
        """Re-fit line widths to the current zoom."""
        x0, x1 = ax.get_xlim()
        ppm = ax.get_window_extent().width / ax.figure.dpi * 72 / max(x1 - x0, 1.0)
        for g in self._groups:
            base = np.maximum(g["wm"] * ppm, 0.9)
            g["fill"].set_linewidths(base)
            g["casing"].set_linewidths(base + (1.3 if g["kind"] == "bridge" else 0.9))
            if "shadow" in g:
                g["shadow"].set_linewidths(base + 0.8)
        for sc, d in self._scaled:
            sc.set_sizes(np.maximum((d * ppm) ** 2, 1.5))
        for a in self._lod["fine"]:
            a.set_visible(ppm > 0.45)
        self.sel.set_linewidths(max(2.0, 12 * ppm))
        self.ppm = ppm
        self._veh_k = max(2.5, (4.2 * ppm) ** 2 * 2.2)

    def set_vehicles(self, x, y, speed_kmh, free_kmh: float = 50.0, kinds=None):
        n = len(x)
        self.veh.set_offsets(np.column_stack([x, y]) if n else np.zeros((0, 2)))
        self.veh.set_array(1 - np.clip(np.asarray(speed_kmh) / free_kmh, 0, 1))
        k = getattr(self, "_veh_k", 6.0)
        sizes = k * np.array([1.0, 2.1, 2.8])[np.asarray(kinds, int)] if (kinds is not None and n) else np.array([k * 1.0])
        self.veh.set_sizes(sizes)


# ---------------------------------------------------------------------- convenience exporters
def _figure(size, dpi, th):
    fig = Figure(figsize=(size[0] / dpi, size[1] / dpi), dpi=dpi, facecolor=th["bg"])
    FigureCanvasAgg(fig)
    ax = fig.add_axes([0, 0, 1, 1])
    return fig, ax


def _auto_subtitle(mode, result):
    m = getattr(result, "metrics", None)
    if mode == "style" or not m or "avg_speed_kmh" not in m:
        return None
    if "total_delay_veh_h" in m:
        return (f"{m['avg_speed_kmh']:.0f} km/h average · delay {m['total_delay_veh_h']:.0f} veh-h · "
                f"{m['pct_over_capacity']:.1f}% of network over capacity")
    return f"{m['avg_speed_kmh']:.0f} km/h average · {m['mean_travel_time_min']:.1f} min mean trip"


def render_png(city, path=None, mode="style", result=None, baseline=None, size=(1600, 1200), dpi=150,
               extent=None, title=None, buildings=True, bottlenecks=0, theme=None, fmt=None, details=True,
               subtitle=None):
    """Render to PNG/SVG/PDF (by extension) or return PNG bytes if ``path`` is None."""
    r = CityRenderer(city, theme)
    fig, ax = _figure(size, dpi, r.th)
    r.draw(ax, mode, result, baseline, buildings, extent, title or (city.name if city.scenario == city.name else f"{city.name} · {city.scenario}"), bottlenecks, details=details,
           subtitle=subtitle or _auto_subtitle(mode, result))
    if path is None:
        buf = io.BytesIO()
        fig.savefig(buf, format="png", dpi=dpi, facecolor=r.th["bg"])
        return buf.getvalue()
    fig.savefig(path, dpi=dpi, facecolor=r.th["bg"], format=fmt)
    return Path(path)


def animate(city, micro, path, fps: int = 20, size=(960, 720), dpi=100, every: int = 1, extent=None,
            max_frames: int = 400, theme=None):
    """Backwards-compatible shortcut; use :func:`cityflow.video.render_video` for all options."""
    from .video import render_video
    return render_video(city, path, micro=micro, size=size, fps=fps, speed=float(every), extent=extent)
