"""Chart tools. Minimal and curvy: rounded bar ends (true circles regardless of the axis scale), round line caps, hairline grid, direct labels, a legend
whenever there are two or more series, text in ink colours (never the series colour), and chart colours that clear the colour-vision gates. Every tool
validates its data and checks its own output, so the agent gets a finished chart or a precise reason it is not.
Each tool takes `theme` (a built-in or saved theme) and `style_json` (one-off token overrides), so nothing is locked."""
from __future__ import annotations
import itertools, json, math, textwrap
import numpy as np
from . import colorlab as cl, design as dz, fonts
from ._core import ToolCollection, ToolResponse, Workspace, err, finite, parse_json

SIZES = {"slide": (11.5, 4.3), "wide": (10.0, 4.6), "square": (6.4, 6.0), "small": (6.4, 4.0), "half": (5.1, 4.3)}
BACKGROUNDS = ("canvas", "surface", "clear")
MAX_POINTS = 20000
DPI = 160


# ------------------------------------------------------------------------------------------------------------------------------------------ plumbing
def _mpl():
    import matplotlib; matplotlib.use("Agg"); import matplotlib.pyplot as plt; fonts.register_matplotlib(); return plt


class Frame:
    """A figure with a header (title, subtitle, legend), a plot area, and a footer (source). Layout is computed in inches, so it is stable across sizes."""

    def __init__(self, d, size, background, title, subtitle="", source="", legend=None, left=0.95, right=0.45, bottom=0.62, ylabel="", xlabel=""):
        plt = _mpl(); self.plt, self.d = plt, d; W, H = SIZES[size]; self.W, self.H = W, H
        self.bg = {"canvas": d.c("canvas"), "surface": d.c("surface"), "clear": d.c("canvas")}[background]; self.clear = background == "clear"
        self.fig = plt.figure(figsize=(W, H), dpi=DPI); self.fig.patch.set_facecolor(self.bg); self.fig.patch.set_alpha(0 if self.clear else 1)
        fam, wt = d.font("display"), d.pairing["display_weight"]; tfp = fonts.mpl_props(fam, wt, 19); self.tfp = tfp
        self.fp = lambda role, weight, size_: fonts.mpl_props(d.font(role), weight, size_)
        per = max(16, int(W * 72 / (19 * 0.54))); lines = textwrap.wrap(title, per)[:3]; self.title_lines = len(textwrap.wrap(title, per))
        y = H - 0.34; self.fig.text(0.5 / W, y / H, "\n".join(lines), fontproperties=tfp, color=d.c("ink"), va="top", ha="left", linespacing=1.12)
        y -= 0.36 * len(lines) + 0.06
        if subtitle: self.fig.text(0.5 / W, y / H, subtitle, fontproperties=self.fp("text", 400, 11.5), color=d.c("muted"), va="top", ha="left"); y -= 0.3
        self.legend_h = 0
        if legend:
            x = 0.5; yy = y - 0.07
            for label, color, kind in legend:
                if kind == "dash": self.fig.add_artist(plt.Line2D([x / W, (x + 0.2) / W], [yy / H] * 2, color=color, lw=1.6, ls=(0, (3, 2)), transform=self.fig.transFigure)); tx = x + 0.28
                else: self.fig.add_artist(plt.Line2D([(x + 0.08) / W], [yy / H], marker="o", ms=7.5, color=color, ls="", markeredgewidth=0, transform=self.fig.transFigure)); tx = x + 0.24
                t = self.fig.text(tx / W, yy / H, label, fontproperties=self.fp("text", 500, 11), color=d.c("ink2"), va="center", ha="left")
                x = tx + len(label) * 0.085 + 0.35
            y -= 0.30; self.legend_h = 0.30
        top = H - y + 0.02; self.top = top
        if source: self.fig.text(0.5 / W, 0.2 / H, source, fontproperties=self.fp("text", 400, 9), color=d.c("muted"), va="bottom", ha="left"); bottom += 0.12
        self.ax = self.fig.add_axes([left / W, bottom / H, (W - left - right) / W, (H - top - bottom) / H]); self.ax.set_facecolor("none")
        for s in ("top", "right", "left"): self.ax.spines[s].set_visible(False)
        self.ax.spines["bottom"].set_color(d.c("line")); self.ax.spines["bottom"].set_linewidth(1.2)
        self.ax.tick_params(length=0, colors=d.c("muted")); self.xlabel, self.ylabel = xlabel, ylabel
        self.px = lambda: (self.ax.get_position().width * W * DPI, self.ax.get_position().height * H * DPI)
        self.scale = W * DPI / 1920                                           # design radii are specified on a 1920 px canvas

    def grid(self, axis="y"):
        self.ax.grid(True, axis=axis, color=self.d.c("line"), lw=1.0); self.ax.set_axisbelow(True)

    def finish(self, path, rounded=False):
        ax, d = self.ax, self.d; self.fig.canvas.draw()
        for axis, label in ((ax.xaxis, self.xlabel), (ax.yaxis, self.ylabel)):
            lo, hi = sorted(axis.get_view_interval()); locs = [t for t in axis.get_majorticklocs() if lo - 1e-9 <= t <= hi + 1e-9]; fmt = axis.get_major_formatter()
            labels = list(axis.get_majorticklabels())
            if not getattr(axis, "_o5_fixed", False) and not isinstance(axis.get_major_locator(), type(None)):
                try:
                    texts = [fmt(t, i) for i, t in enumerate(locs)]
                    (ax.set_xticks if axis is ax.xaxis else ax.set_yticks)(locs); (ax.set_xticklabels if axis is ax.xaxis else ax.set_yticklabels)(texts, fontproperties=self.fp("text", 400, 10.5), color=d.c("muted"))
                except Exception: pass
        if self.xlabel: ax.set_xlabel(self.xlabel, fontproperties=self.fp("text", 500, 11), color=d.c("muted"), labelpad=8)
        if self.ylabel: ax.set_ylabel(self.ylabel, fontproperties=self.fp("text", 500, 11), color=d.c("muted"), labelpad=8)
        probs = check_figure(self.fig, ax); self.fig.savefig(path, facecolor=self.fig.get_facecolor(), transparent=self.clear, dpi=DPI); self.plt.close(self.fig)
        if rounded: round_corners(path, int(d.r("lg") * self.scale))
        return probs


def round_corners(path, radius_px):
    from PIL import Image, ImageDraw
    im = Image.open(path).convert("RGBA"); W, H = im.size; m = Image.new("L", (W * 2, H * 2), 0); ImageDraw.Draw(m).rounded_rectangle((0, 0, W * 2 - 1, H * 2 - 1), radius=radius_px * 2, fill=255)
    im.putalpha(m.resize((W, H), Image.LANCZOS)); im.save(path, dpi=(DPI, DPI))


def check_figure(fig, ax) -> list[str]:
    """Overlapping or clipped text is the commonest visible defect in agent-made charts; measure it instead of hoping."""
    fig.canvas.draw(); r = fig.canvas.get_renderer(); W, H = fig.canvas.get_width_height(); problems = []
    hidden = set()
    for a in fig.axes:
        for axis in (a.xaxis, a.yaxis):
            lo, hi = sorted(axis.get_view_interval()); eps = 1e-9 * max(1.0, abs(hi - lo))
            for loc, lab in zip(axis.get_majorticklocs(), axis.get_majorticklabels()):
                if loc < lo - eps or loc > hi + eps: hidden.add(id(lab))
    items = [(a, a.get_window_extent(r)) for a in fig.findobj(lambda o: hasattr(o, "get_text") and hasattr(o, "get_window_extent")) if a.get_visible() and a.get_text().strip() and id(a) not in hidden]
    for a, bb in items:
        if bb.x0 < -2 or bb.y0 < -2 or bb.x1 > W + 2 or bb.y1 > H + 2: problems.append(f"text clipped by the image edge: '{a.get_text()[:30]}'")
    xt = [(a, bb) for a, bb in items if a in ax.get_xticklabels()]
    for (a1, b1), (a2, b2) in itertools.combinations(xt, 2):
        if b1.overlaps(b2) and min(b1.width, b2.width) > 4: problems.append("x tick labels overlap: shorten the labels, rotate them, or use a horizontal bar chart"); break
    return problems[:6]


def rounded_pts(x0, y0, x1, y1, rx, ry, corners=(1, 1, 1, 1), n=16):
    """Polygon for a rectangle with elliptical corner radii (data units chosen so the corners look circular on screen). corners = (top-left, top-right,
    bottom-right, bottom-left). Points run counter-clockwise from the right edge so the arcs join cleanly."""
    t = np.linspace(0, np.pi / 2, n); pts = []; tl, tr, br, bl = corners
    def corner(cx, cy, a0, on, ox, oy):
        if on: pts.extend((cx + rx * np.cos(a0 + k), cy + ry * np.sin(a0 + k)) for k in t)
        else: pts.append((cx + ox * rx, cy + oy * ry))                      # square corner: the true corner point
    corner(x1 - rx, y1 - ry, 0.0, tr, 1, 1); corner(x0 + rx, y1 - ry, np.pi / 2, tl, -1, 1); corner(x0 + rx, y0 + ry, np.pi, bl, -1, -1); corner(x1 - rx, y0 + ry, 3 * np.pi / 2, br, 1, -1)
    return np.array(pts)


def _opts(theme, style_json, size, ws, background="canvas"):
    try: d = dz.resolve(ws, theme, style_json)
    except ValueError as e: return None, err("bad_style", str(e))
    if size not in SIZES: return None, err("bad_option", f"size in {list(SIZES)}")
    if background not in BACKGROUNDS: return None, err("bad_option", f"background in {list(BACKGROUNDS)}")
    return d, None


def _text_req(**kw):
    for k, v in kw.items():
        if not isinstance(v, str) or not v.strip(): return err("missing_text", f"{k} is required: an unlabeled axis or a vague title is the most common chart defect")


def build(root) -> ToolCollection:
    ws = root if isinstance(root, Workspace) else Workspace(root); tc = ToolCollection()

    @tc
    def make_line_chart(path: str, title: str, series_json: str, x_label: str, y_label: str, x_json: str = "", subtitle: str = "", source: str = "",
                        theme: str = "fog", style_json: str = "", size: str = "slide", background: str = "canvas", card: bool = False, log_y: bool = False,
                        label_last_point: bool = True) -> ToolResponse:
        """Draw a line chart (trend, convergence, time series): round-capped lines, direct end labels, a legend for two or more series, hairline grid.

        Args:
            path: Output PNG path inside the workspace, for example charts/convergence.png.
            title: The takeaway as a sentence ("CMA-ES reaches feasibility in 80 runs"), not a topic ("Results").
            series_json: JSON object {series_name: [y values]} or {series_name: {"x": [...], "y": [...]}}. At most 6 series.
            x_label: Axis label for x, with units.
            y_label: Axis label for y, with units.
            x_json: Optional shared x values as a JSON list when series are plain lists. Defaults to 0..n-1.
            subtitle: Optional one-line context under the title.
            source: Optional small footnote, such as "30 seeds, MuJoCo 3.16".
            theme: Built-in theme (fog, ink, moss, petal) or a saved custom theme name.
            style_json: Optional JSON of token overrides for this chart only, such as {"accent": "#F26B21", "font": "editorial"}.
            size: slide (a full slide), half (beside text on a slide), wide, square or small.
            background: canvas (matches the page), surface (a white card colour) or clear (transparent).
            card: Round the image corners so it works as a card on a slide.
            log_y: Use a log y axis (all values must be positive).
            label_last_point: Write each series name beside its last point.
        """
        try: out = ws.out(path, ".png")
        except ValueError as e: return err("bad_path", str(e))
        d, e = _opts(theme, style_json, size, ws, background)
        if e: return e
        bad = _text_req(title=title, x_label=x_label, y_label=y_label)
        if bad: return bad
        s, e = parse_json(series_json, "series_json")
        if e: return e
        if not isinstance(s, dict) or not s: return err("bad_series", "series_json must be an object {name: [numbers]} (or {name: {x:[..], y:[..]}})")
        if len(s) > 6: return err("too_many_series", "more than 6 lines cannot be told apart; keep the 5 that matter and fold the rest into 'Other'")
        xs = None
        if x_json:
            xs, e = parse_json(x_json, "x_json")
            if e: return e
        pal = d.palette(6); names = list(s); legend = [(n, pal[i], "dot") for i, n in enumerate(names)] if len(names) >= 2 else None
        endpad = (max(len(n) for n in names) * 0.085 + 0.5) if label_last_point and len(names) >= 2 else 0.45
        fr = Frame(d, size, background, title, subtitle, source, legend, right=endpad, xlabel=x_label, ylabel=y_label); ax = fr.ax; fr.grid("y"); warn = []; ends = []
        for i, name in enumerate(names):
            v = s[name]; x, y = (v["x"], v["y"]) if isinstance(v, dict) else (xs or list(range(len(v))), v)
            if len(x) != len(y) or len(y) == 0: fr.plt.close(fr.fig); return err("length_mismatch", f"series '{name}' has x and y of different lengths or is empty")
            if len(y) > MAX_POINTS: fr.plt.close(fr.fig); return err("too_many_points", f"series '{name}' has {len(y)} points; downsample to under {MAX_POINTS}")
            ya = np.array(y, float); xa = np.array(x, float)
            if not np.all(np.isfinite(ya)): warn.append(f"series '{name}' has NaN/inf values, which were dropped"); k = np.isfinite(ya); xa, ya = xa[k], ya[k]
            if log_y and np.any(ya <= 0): fr.plt.close(fr.fig); return err("log_needs_positive", "log_y requires all values > 0")
            ax.plot(xa, ya, color=pal[i], lw=2.8, solid_capstyle="round", solid_joinstyle="round", zorder=3)
            if len(ya): ax.plot([xa[-1]], [ya[-1]], "o", color=pal[i], ms=9, markeredgecolor=d.c(fr.bg) if False else fr.bg, markeredgewidth=2.4, zorder=4); ends.append((name, xa[-1], ya[-1]))
        if log_y: ax.set_yscale("log")
        ax.margins(x=0.02, y=0.08); ax.yaxis.set_major_locator(fr.plt.MaxNLocator(5)) if not log_y else None
        if all(float(v).is_integer() for nm in names for v in (s[nm]['x'] if isinstance(s[nm], dict) else (xs or range(len(s[nm]))))): ax.xaxis.set_major_locator(fr.plt.MaxNLocator(integer=True))
        if label_last_point and len(names) >= 2:
            for name, x_, y_ in ends: ax.annotate(name, (x_, y_), xytext=(9, 0), textcoords="offset points", va="center", fontproperties=fr.fp("text", 500, 11), color=d.c("ink2"), annotation_clip=False)
        probs = fr.finish(out, rounded=card)
        return ToolResponse(output=dict(ok=True, path=ws.rel(out), problems=probs, warnings=warn, series=names, colors=pal[:len(names)]), files=[str(out)])

    @tc
    def make_bar_chart(path: str, title: str, categories_json: str, values_json: str, y_label: str, x_label: str = "", errors_json: str = "", highlight: str = "",
                       horizontal: bool = False, value_format: str = "{:.3g}", subtitle: str = "", source: str = "", theme: str = "fog", style_json: str = "",
                       size: str = "slide", background: str = "canvas", card: bool = False) -> ToolResponse:
        """Draw a bar chart with fully rounded bar ends, value labels, optional error bars, and one highlighted bar (the winner or the baseline).

        Args:
            path: Output PNG path inside the workspace.
            title: The takeaway as a sentence.
            categories_json: JSON list of category names, in display order.
            values_json: JSON list of numbers, same length as categories.
            y_label: Axis label with units (for horizontal bars this labels the value axis).
            x_label: Optional label for the category axis.
            errors_json: Optional JSON list of symmetric error half-widths, same length.
            highlight: Optional category name drawn in the accent colour; all others in a quiet tone.
            horizontal: Horizontal bars. Prefer this for more than 6 categories or long names.
            value_format: Python format string for the labels on the bars.
            subtitle: Optional one-line context.
            source: Optional footnote.
            theme: Built-in theme (fog, ink, moss, petal) or a saved custom theme name.
            style_json: Optional JSON of token overrides for this chart only.
            size: slide, half, wide, square or small.
            background: canvas, surface or clear.
            card: Round the image corners so it works as a card on a slide.
        """
        try: out = ws.out(path, ".png")
        except ValueError as e: return err("bad_path", str(e))
        d, e = _opts(theme, style_json, size, ws, background)
        if e: return e
        cats, e = parse_json(categories_json, "categories_json")
        if e: return e
        vals, e = parse_json(values_json, "values_json")
        if e: return e
        errs = None
        if errors_json:
            errs, e = parse_json(errors_json, "errors_json")
            if e: return e
        if not isinstance(cats, list) or not isinstance(vals, list) or len(cats) != len(vals) or not cats: return err("length_mismatch", "categories and values must be lists of equal, non-zero length")
        if not all(finite(v) for v in vals): return err("bad_values", "values must all be finite numbers")
        if errs is not None and (len(errs) != len(vals) or not all(finite(v) and v >= 0 for v in errs)): return err("bad_errors", "errors must be non-negative numbers, one per bar")
        if len(cats) > 25: return err("too_many_bars", "more than 25 bars is unreadable; show the top 10 and the baseline")
        bad = _text_req(title=title, y_label=y_label)
        if bad: return bad
        n = len(cats); lab_w = max(len(str(c)) for c in cats) * 0.085 + 0.3
        fr = Frame(d, size, background, title, subtitle, source, None, left=(lab_w + 0.4) if horizontal else 0.95, right=0.7 if horizontal else 0.45, ylabel="" if horizontal else y_label, xlabel=y_label if horizontal else x_label)
        ax = fr.ax; pos = np.arange(n); vmax = max(max(vals), 0) + (max(errs) if errs else 0); vmin = min(min(vals), 0)
        quiet = cl.mix(d.c("canvas"), d.c("ink"), 0.22 if d.mode == "light" else 0.22); cols = [d.c("accent") if (highlight and str(c) == highlight) else (quiet if highlight else d.c("accent")) for c in cats]
        if horizontal: ax.set_xlim(vmin * 1.05 if vmin < 0 else 0, vmax * 1.18 + 1e-9); ax.set_ylim(n - 0.4, -0.6); ax.spines["bottom"].set_visible(False); fr.grid("x")
        else: ax.set_ylim(vmin * 1.1 if vmin < 0 else 0, vmax * 1.16 + 1e-9); ax.set_xlim(-0.6, n - 0.4); fr.grid("y")
        bw = 0.56; wpx, hpx = fr.px(); xr, yr = ax.get_xlim(), ax.get_ylim(); ppx, ppy = wpx / abs(xr[1] - xr[0]), hpx / abs(yr[1] - yr[0]); R = d.r("lg") * fr.scale
        for i, v in enumerate(vals):
            if horizontal:
                thick = bw * ppy; r = min(R, thick / 2, abs(v) * ppx / 2); pts = rounded_pts(min(0, v), i - bw / 2, max(0, v), i + bw / 2, r / ppx, r / ppy * (1 if yr[0] > yr[1] else 1), corners=(0, 1, 1, 0) if v >= 0 else (1, 0, 0, 1))
            else:
                thick = bw * ppx; r = min(R, thick / 2, abs(v) * ppy / 2); pts = rounded_pts(i - bw / 2, min(0, v), i + bw / 2, max(0, v), r / ppx, r / ppy, corners=(1, 1, 0, 0) if v >= 0 else (0, 0, 1, 1))
            ax.add_patch(fr.plt.Polygon(pts, closed=True, facecolor=cols[i], edgecolor="none", zorder=3))
            if errs:
                e_ = errs[i]; kw = dict(color=d.c("ink2"), lw=1.6, solid_capstyle="round", zorder=5)
                (ax.plot([v - e_, v + e_], [i, i], **kw) if horizontal else ax.plot([i, i], [v - e_, v + e_], **kw))
            lab = value_format.format(v); off = (errs[i] if errs else 0)
            if horizontal: ax.annotate(lab, (v + off, i), xytext=(9, 0), textcoords="offset points", va="center", fontproperties=fr.fp("text", 600, 11.5), color=d.c("ink"))
            else: ax.annotate(lab, (i, v + off), xytext=(0, 8), textcoords="offset points", ha="center", fontproperties=fr.fp("text", 600, 11.5), color=d.c("ink"))
        labs = [str(c) for c in cats]
        if horizontal: ax.set_yticks(pos, labs, fontproperties=fr.fp("text", 500, 11)); ax.xaxis.set_major_locator(fr.plt.MaxNLocator(5)); ax.tick_params(axis="y", pad=12)
        else: ax.set_xticks(pos, labs, fontproperties=fr.fp("text", 500, 11)); ax.yaxis.set_major_locator(fr.plt.MaxNLocator(5))
        for t in (ax.get_yticklabels() if horizontal else ax.get_xticklabels()): t.set_color(d.c("ink2"))
        fr.xlabel_done = True; probs = fr.finish(out, rounded=card)
        return ToolResponse(output=dict(ok=True, path=ws.rel(out), problems=probs), files=[str(out)])

    @tc
    def make_comparison_chart(path: str, title: str, names_json: str, means_json: str, lows_json: str, highs_json: str, y_label: str, baseline: str = "",
                              higher_is_better: bool = True, subtitle: str = "", source: str = "", theme: str = "fog", style_json: str = "", size: str = "slide",
                              background: str = "canvas", card: bool = False) -> ToolResponse:
        """Compare candidates with confidence intervals against a baseline, so a difference smaller than the noise is visibly not a difference.
        Each row shows a rounded interval and a dot for the mean; candidates whose interval clears the baseline are drawn in the accent colour.

        Args:
            path: Output PNG path inside the workspace.
            title: The takeaway as a sentence.
            names_json: JSON list of candidate names.
            means_json: JSON list of mean values.
            lows_json: JSON list of interval lower bounds (for example a 95 percent bootstrap interval).
            highs_json: JSON list of interval upper bounds.
            y_label: Axis label with units.
            baseline: Name of the baseline candidate (must be in names). Gets the dashed reference line.
            higher_is_better: Direction used to decide which intervals clear the baseline.
            subtitle: Optional one-line context.
            source: Optional footnote.
            theme: Built-in theme (fog, ink, moss, petal) or a saved custom theme name.
            style_json: Optional JSON of token overrides for this chart only.
            size: slide, half, wide, square or small.
            background: canvas, surface or clear.
            card: Round the image corners so it works as a card on a slide.
        """
        try: out = ws.out(path, ".png")
        except ValueError as e: return err("bad_path", str(e))
        d, e = _opts(theme, style_json, size, ws, background)
        if e: return e
        L = []
        for nm, js in (("names_json", names_json), ("means_json", means_json), ("lows_json", lows_json), ("highs_json", highs_json)):
            v, e = parse_json(js, nm)
            if e: return e
            L.append(v)
        names, m, lo, hi = L
        if not (len(names) == len(m) == len(lo) == len(hi)) or not names: return err("length_mismatch", "all four lists must have the same non-zero length")
        if not all(finite(v) for v in list(m) + list(lo) + list(hi)): return err("bad_values", "means and bounds must be finite numbers")
        if any(l > mm or mm > h for l, mm, h in zip(lo, m, hi)): return err("bad_interval", "each low must be <= mean <= high")
        if baseline and baseline not in names: return err("unknown_baseline", f"baseline '{baseline}' is not in names")
        bad = _text_req(title=title, y_label=y_label)
        if bad: return bad
        n = len(names); bi = names.index(baseline) if baseline else None; clears = []
        for i in range(n):
            if bi is not None and i != bi and ((lo[i] > hi[bi]) if higher_is_better else (hi[i] < lo[bi])): clears.append(names[i])
        quiet = cl.mix(d.c("canvas"), d.c("ink"), 0.40 if d.mode == "light" else 0.5)
        legend = [("clears the baseline", d.c("accent"), "dot"), ("overlaps the baseline", quiet, "dot")] + ([("baseline", d.c("muted"), "dash")] if bi is not None else [])
        lab_w = max(len(x) for x in names) * 0.085 + 0.3; fr = Frame(d, size, background, title, subtitle, source, legend, left=lab_w + 0.4, right=0.9, xlabel=y_label); ax = fr.ax; fr.grid("x")
        span = max(hi) - min(lo) or 1.0; ax.set_xlim(min(lo) - 0.12 * span, max(hi) + 0.2 * span); ax.set_ylim(n - 0.45, -0.55); ax.spines["bottom"].set_visible(False)
        if bi is not None: ax.axvline(m[bi], color=d.c("muted"), lw=1.5, ls=(0, (4, 3)), zorder=2)
        for i in range(n):
            col = d.c("accent") if names[i] in clears else quiet
            ax.plot([lo[i], hi[i]], [i, i], color=col, lw=11, solid_capstyle="round", alpha=0.28, zorder=3); ax.plot([lo[i], hi[i]], [i, i], color=col, lw=2.2, solid_capstyle="round", zorder=4)
            ax.plot([m[i]], [i], "o", color=col, ms=12, markeredgecolor=fr.bg, markeredgewidth=2.4, zorder=5)
            ax.annotate(f"{m[i]:.3g}", (hi[i], i), xytext=(14, 0), textcoords="offset points", va="center", fontproperties=fr.fp("text", 600, 11.5), color=d.c("ink"))
        ax.set_yticks(range(n), names, fontproperties=fr.fp("text", 500, 11)); ax.tick_params(axis="y", pad=12); [t.set_color(d.c("ink2")) for t in ax.get_yticklabels()]; ax.xaxis.set_major_locator(fr.plt.MaxNLocator(6))
        probs = fr.finish(out, rounded=card)
        return ToolResponse(output=dict(ok=True, path=ws.rel(out), problems=probs, clearly_better_than_baseline=clears), files=[str(out)])

    @tc
    def make_scatter_chart(path: str, title: str, x_json: str, y_json: str, x_label: str, y_label: str, groups_json: str = "", highlight_json: str = "",
                           subtitle: str = "", source: str = "", theme: str = "fog", style_json: str = "", size: str = "slide", background: str = "canvas",
                           card: bool = False) -> ToolResponse:
        """Draw a scatter plot, for example parameter versus outcome or a trade-off between two objectives, with optional groups and ringed highlights.

        Args:
            path: Output PNG path inside the workspace.
            title: The takeaway as a sentence.
            x_json: JSON list of x values.
            y_json: JSON list of y values, same length.
            x_label: Axis label with units.
            y_label: Axis label with units.
            groups_json: Optional JSON list of group labels (one per point), such as "feasible" and "failed". At most 4 groups.
            highlight_json: Optional JSON list of point indexes to ring, such as the chosen design.
            subtitle: Optional one-line context.
            source: Optional footnote.
            theme: Built-in theme (fog, ink, moss, petal) or a saved custom theme name.
            style_json: Optional JSON of token overrides for this chart only.
            size: slide, half, wide, square or small.
            background: canvas, surface or clear.
            card: Round the image corners so it works as a card on a slide.
        """
        try: out = ws.out(path, ".png")
        except ValueError as e: return err("bad_path", str(e))
        d, e = _opts(theme, style_json, size, ws, background)
        if e: return e
        x, e = parse_json(x_json, "x_json")
        if e: return e
        y, e = parse_json(y_json, "y_json")
        if e: return e
        if len(x) != len(y) or not x or len(x) > MAX_POINTS: return err("length_mismatch", f"x and y must have equal length between 1 and {MAX_POINTS}")
        if not all(finite(v) for v in list(x) + list(y)): return err("bad_values", "x and y must be finite numbers")
        g = None
        if groups_json:
            g, e = parse_json(groups_json, "groups_json")
            if e: return e
            if len(g) != len(x) or len(set(g)) > 4: return err("bad_groups", "groups must have one label per point and at most 4 distinct labels (scatter colours must all stay distinguishable)")
        hl = []
        if highlight_json:
            hl, e = parse_json(highlight_json, "highlight_json")
            if e: return e
            if not all(isinstance(i, int) and 0 <= i < len(x) for i in hl): return err("bad_highlight", "highlight indexes must be valid point indexes")
        bad = _text_req(title=title, x_label=x_label, y_label=y_label)
        if bad: return bad
        pal = d.palette(4); labs = list(dict.fromkeys(g)) if g else []; legend = [(str(l), pal[i], "dot") for i, l in enumerate(labs)] if len(labs) >= 2 else None
        fr = Frame(d, size, background, title, subtitle, source, legend, xlabel=x_label, ylabel=y_label); ax = fr.ax; fr.grid("y"); ax.grid(True, axis="x", color=d.c("line"), lw=0.6, alpha=0.6); xa, ya = np.array(x, float), np.array(y, float); a = 0.9 if len(x) < 300 else 0.5; s_ = 70 if len(x) < 300 else 30
        if g:
            for i, lab in enumerate(labs): k = np.array([gg == lab for gg in g]); ax.scatter(xa[k], ya[k], s=s_, color=pal[i], alpha=a, edgecolors=fr.bg, linewidths=1.4, zorder=3)
        else: ax.scatter(xa, ya, s=s_, color=d.c("accent"), alpha=a, edgecolors=fr.bg, linewidths=1.4, zorder=3)
        if hl: ax.scatter(xa[hl], ya[hl], s=260, facecolors="none", edgecolors=d.c("ink"), linewidths=2.2, zorder=4)
        ax.margins(0.08); ax.xaxis.set_major_locator(fr.plt.MaxNLocator(6)); ax.yaxis.set_major_locator(fr.plt.MaxNLocator(5))
        probs = fr.finish(out, rounded=card)
        return ToolResponse(output=dict(ok=True, path=ws.rel(out), problems=probs, n_points=len(x)), files=[str(out)])

    @tc
    def make_heatmap_chart(path: str, title: str, matrix_json: str, row_labels_json: str, col_labels_json: str, value_label: str, x_label: str = "", y_label: str = "",
                           annotate: bool = True, subtitle: str = "", source: str = "", theme: str = "fog", style_json: str = "", size: str = "slide",
                           background: str = "canvas", card: bool = False) -> ToolResponse:
        """Draw a heatmap of rounded cells, for example success rate over two design parameters, on a one-hue ramp where darker (or brighter, in a dark theme) means more.

        Args:
            path: Output PNG path inside the workspace.
            title: The takeaway as a sentence.
            matrix_json: JSON list of rows, each a list of numbers (null for missing cells).
            row_labels_json: JSON list of row labels.
            col_labels_json: JSON list of column labels.
            value_label: What the colour means, with units, shown beside the ramp.
            x_label: Optional label for the columns axis.
            y_label: Optional label for the rows axis.
            annotate: Write the value inside each cell when the grid is at most 12 by 12.
            subtitle: Optional one-line context.
            source: Optional footnote.
            theme: Built-in theme (fog, ink, moss, petal) or a saved custom theme name.
            style_json: Optional JSON of token overrides for this chart only.
            size: slide, half, wide, square or small.
            background: canvas, surface or clear.
            card: Round the image corners so it works as a card on a slide.
        """
        try: out = ws.out(path, ".png")
        except ValueError as e: return err("bad_path", str(e))
        d, e = _opts(theme, style_json, size, ws, background)
        if e: return e
        M, e = parse_json(matrix_json, "matrix_json")
        if e: return e
        R, e = parse_json(row_labels_json, "row_labels_json")
        if e: return e
        C, e = parse_json(col_labels_json, "col_labels_json")
        if e: return e
        try: A = np.array([[np.nan if v is None else float(v) for v in row] for row in M], float)
        except Exception: return err("bad_matrix", "matrix must be a rectangular list of numbers or null")
        if A.ndim != 2 or A.shape != (len(R), len(C)): return err("shape_mismatch", f"matrix is {A.shape} but labels give ({len(R)}, {len(C)})")
        if A.size == 0 or A.shape[0] > 40 or A.shape[1] > 40: return err("bad_size", "grid must be between 1x1 and 40x40")
        bad = _text_req(title=title, value_label=value_label)
        if bad: return bad
        ramp = d.sequential(7); lo_, hi_ = np.nanmin(A), np.nanmax(A); span = (hi_ - lo_) or 1.0
        def color(v):
            t = (v - lo_) / span * (len(ramp) - 1); i = int(min(max(math.floor(t), 0), len(ramp) - 2)); return cl.mix(ramp[i], ramp[i + 1], t - i)
        lab_w = max(len(str(r)) for r in R) * 0.085 + 0.3; fr = Frame(d, size, background, title, subtitle, source, None, left=lab_w + 0.5, right=1.5, xlabel=x_label, ylabel=y_label); ax = fr.ax
        nr, nc = A.shape; ax.set_xlim(-0.5, nc - 0.5); ax.set_ylim(nr - 0.5, -0.5); ax.spines["bottom"].set_visible(False); wpx, hpx = fr.px(); ppx, ppy = wpx / nc, hpx / nr; gap = 0.06
        r = min(d.r("md") * fr.scale, ppx * (1 - gap) / 2, ppy * (1 - gap) / 2)
        for i in range(nr):
            for j in range(nc):
                v = A[i, j]
                if not np.isfinite(v): continue
                c = color(v); ax.add_patch(fr.plt.Polygon(rounded_pts(j - 0.5 + gap / 2, i - 0.5 + gap / 2, j + 0.5 - gap / 2, i + 0.5 - gap / 2, r / ppx, r / ppy), closed=True, facecolor=c, edgecolor="none", zorder=3))
                if annotate and nr <= 12 and nc <= 12: ax.text(j, i, f"{v:.2g}", ha="center", va="center", fontproperties=fr.fp("text", 600, 10.5), color=cl.on_color(c), zorder=4)
        ax.set_xticks(range(nc), [str(c) for c in C], fontproperties=fr.fp("text", 500, 10.5)); ax.set_yticks(range(nr), [str(x) for x in R], fontproperties=fr.fp("text", 500, 10.5)); ax.tick_params(axis="both", pad=10)
        for t in list(ax.get_xticklabels()) + list(ax.get_yticklabels()): t.set_color(d.c("ink2"))
        W, H = fr.W, fr.H; x0 = W - 1.25; top_in = fr.top + 0.2
        for k, c in enumerate(ramp[::-1]): fr.fig.add_artist(fr.plt.Rectangle((x0 / W, (H - top_in - 0.28 * (k + 1)) / H), 0.2 / W, 0.26 / H, facecolor=c, edgecolor="none", transform=fr.fig.transFigure))
        fr.fig.text((x0 + 0.3) / W, (H - top_in - 0.13) / H, f"{hi_:.3g}", fontproperties=fr.fp("text", 500, 10), color=d.c("ink2"), va="center"); fr.fig.text((x0 + 0.3) / W, (H - top_in - 0.28 * len(ramp) + 0.13) / H, f"{lo_:.3g}", fontproperties=fr.fp("text", 500, 10), color=d.c("ink2"), va="center")
        fr.fig.text(x0 / W, (H - top_in + 0.18) / H, value_label, fontproperties=fr.fp("text", 500, 9.5), color=d.c("muted"), va="center")
        probs = fr.finish(out, rounded=card)
        return ToolResponse(output=dict(ok=True, path=ws.rel(out), problems=probs, shape=list(A.shape)), files=[str(out)])

    return tc
