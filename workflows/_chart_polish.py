"""Finishing touches applied to every workflow chart, so a figure drawn in one line still looks designed.

Draw code stays simple (a bar call, a plot call). This pass adds what a careful designer would add by hand:
value labels on bars, human wording for snake_case names, whole-number ticks for counts, a zero baseline for
non-negative data, and titles that wrap instead of running off the page.
"""
from __future__ import annotations

import textwrap


def humanize(text: str) -> str:
    """'shortest_path' -> 'shortest path' (identifiers read as words; real text is left alone)."""
    if isinstance(text, str) and "_" in text and " " not in text.strip():
        return text.replace("_", " ")
    return text


def _fmt(v: float) -> str:
    if abs(v) >= 1000:
        return f"{v:,.0f}"
    if abs(v) >= 100:
        return f"{v:.0f}"
    if abs(v) >= 10:
        return f"{v:.1f}".rstrip("0").rstrip(".")
    return f"{v:.3g}"


def _label_bars(ax, ink: str) -> None:
    for container in ax.containers:
        if not hasattr(container, "patches") or not 0 < len(container.patches) <= 16:
            continue
        horizontal = getattr(container, "orientation", "vertical") == "horizontal"
        values = [(p.get_width() if horizontal else p.get_height()) for p in container.patches]
        ax.bar_label(container, labels=[_fmt(v) for v in values], padding=4, fontsize=10, color=ink)
        ax.margins(x=0.12) if horizontal else ax.margins(y=0.12)


def _whole_numbers(ax) -> None:
    from matplotlib.ticker import MaxNLocator
    lines = [ln for ln in ax.get_lines() if len(ln.get_xdata()) > 1]
    if not lines:
        return
    try:
        xs = [float(x) for ln in lines for x in ln.get_xdata()]
    except (TypeError, ValueError):
        return
    if xs and all(abs(x - round(x)) < 1e-9 for x in xs) and (max(xs) - min(xs)) <= 40:
        ax.xaxis.set_major_locator(MaxNLocator(integer=True))


def _zero_baseline(ax) -> None:
    """Start a line chart at zero when every plotted value is non-negative; never hides points that are below it (scatter included)."""
    lines = [ln for ln in ax.get_lines() if len(ln.get_ydata()) > 2]          # two-point lines are reference rules, not data
    if not lines or ax.get_yscale() != "linear":
        return
    try:
        ys = [float(y) for ln in lines for y in ln.get_ydata() if y == y]
        for coll in ax.collections:
            off = getattr(coll, "get_offsets", lambda: [])()
            ys += [float(row[1]) for row in off if len(row) > 1 and row[1] == row[1]]
    except (TypeError, ValueError):
        return
    lo, hi = ax.get_ylim()
    if ys and min(ys) >= 0 and lo < 0 < hi:
        ax.set_ylim(bottom=0)


def _steady_axis(ax) -> None:
    """A line that barely moves (spread under 0.1% of its level) gets a calm window instead of matplotlib's '1e-7+4.5e-1' offset ticks."""
    try:
        ys = [v for line in ax.get_lines() if len(line.get_ydata()) > 2 for v in line.get_ydata() if v == v and abs(v) != float("inf")]
        if not ys or ax.get_yscale() != "linear":
            return
        lo, hi = min(ys), max(ys)
        if hi - lo <= 1e-3 * max(abs(lo), abs(hi), 1e-9):
            mid = (lo + hi) / 2
            pad = max(0.05 * abs(mid), 0.05)
            ax.set_ylim(mid - pad, mid + pad)
        ax.ticklabel_format(axis="y", useOffset=False)
    except Exception:
        pass


def polish(fig, axs, title_artists=()) -> None:
    ink = "#1f2937"
    try:
        ink = fig.axes[0].title.get_color() or ink
    except Exception:
        pass
    fig.canvas.draw()                      # tick labels exist only once drawn
    for ax in axs.ravel():
        _label_bars(ax, ink)
        _whole_numbers(ax)
        _zero_baseline(ax)
        _steady_axis(ax)
        for axis in (ax.xaxis, ax.yaxis):
            labels = axis.get_ticklabels()
            texts = [t.get_text() for t in labels]
            if any("_" in t and " " not in t.strip() for t in texts):
                rotation = labels[0].get_rotation() if labels else 0
                ha = labels[0].get_ha() if labels else "center"
                ticks = [t for t in axis.get_ticklocs()]
                axis.set_ticks(ticks)
                axis.set_ticklabels([humanize(t) for t in texts], rotation=rotation, ha=ha)
        legend = ax.get_legend()
        if legend:
            for text in legend.get_texts():
                text.set_text(humanize(text.get_text()))
    wrap_titles(fig, [*(t for a in axs.ravel() for t in (a.title, a._left_title, a._right_title)), *title_artists])


def wrap_titles(fig, artists) -> None:
    """Break any title wider than the figure into lines so it is never cut off."""
    try:
        renderer = fig.canvas.get_renderer()
        full = fig.get_figwidth() * fig.dpi
        for art in artists:
            text = art.get_text()
            if not text:
                continue
            for _ in range(4):
                ext = art.get_window_extent(renderer)
                limit = max(full * 0.5, full * 0.93 - ext.x0)          # room from where the title starts to the page edge
                if ext.width <= limit:
                    break
                chars = max(18, int(len(text.replace("\n", " ")) * limit / ext.width) - 2)
                text = textwrap.fill(text.replace("\n", " "), chars)
                art.set_text(text)
    except Exception:
        pass
