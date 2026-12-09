"""Chart painters for the voting study: each takes a themed matplotlib axes (from ``Session.figure``) and draws one idea.

One colour per voting system everywhere, so a reader can follow a system across charts.
"""
from __future__ import annotations

import numpy as np

from . import systems as S

COLOUR = {"plurality": "#D9703F", "runoff": "#E0A82E", "irv": "#8a63d2", "borda": "#C8507C", "approval": "#7C8DA6",
          "score": "#2A9D8F", "star": "#12805C", "condorcet": "#3A67A8"}
INK, MUTED, GRID = "#10131A", "#5E6881", "#E8EBF2"
BLUES = ["#F2F4F8", "#DCE6F5", "#B7CBE8", "#8CA9D6", "#5F86C0", "#3A67A8", "#264B85"]


def _cmap(lo=None):
    from matplotlib.colors import LinearSegmentedColormap
    return LinearSegmentedColormap.from_list("fog", BLUES)


def _text_on(v: float) -> str:
    return "white" if v > 0.62 else INK


def _clean(ax):
    ax.grid(False)
    for sp in ax.spines.values():
        sp.set_visible(False)
    ax.tick_params(length=0)


def dumbbell(ax, honest: dict, tactical: dict, tactical_pct: int) -> None:
    """Honest vs tactical voter satisfaction per system, with 95% intervals; best at the top."""
    order = sorted(S.SYSTEMS, key=lambda s: tactical[s][0])
    for i, s in enumerate(order):
        h, t = honest[s], tactical[s]
        col = COLOUR[s]
        ax.plot([h[0], t[0]], [i, i], color=col, lw=3.5, alpha=0.35, solid_capstyle="round", zorder=1)
        ax.errorbar(h[0], i, xerr=1.96 * h[1], fmt="o", ms=9, mfc="white", mec=col, mew=2.2, ecolor=col, elinewidth=1.4, capsize=0, zorder=3)
        ax.errorbar(t[0], i, xerr=1.96 * t[1], fmt="o", ms=9, color=col, ecolor=col, elinewidth=1.4, capsize=0, zorder=4)
        hi = max(h[0] + 1.96 * h[1], t[0] + 1.96 * t[1])
        ax.text(hi + 0.012, i, f"{t[0] * 100:.1f}%", va="center", ha="left", fontsize=11.5, fontweight="bold", color=INK)
    ax.set_yticks(range(len(order)), [S.LABELS[s] for s in order], fontsize=11.5)
    lo = min(min(honest[s][0], tactical[s][0]) for s in S.SYSTEMS)
    ax.set_xlim(np.floor(lo * 20) / 20 - 0.02, 1.04)
    ax.xaxis.set_major_formatter(lambda v, _: f"{v * 100:.0f}%")
    ax.grid(axis="x", color=GRID)
    ax.grid(axis="y", visible=False)
    ax.plot([], [], "o", mfc="white", mec=MUTED, mew=2, ms=9, label="all voters honest")
    ax.plot([], [], "o", color=MUTED, ms=9, label=f"{tactical_pct}% of voters tactical")
    ax.legend(loc="lower right", fontsize=10.5, labelcolor=INK)


def tactics(ax, series: dict, levels) -> None:
    """VSE against the share of tactical voters, one line per system, labelled at the right end."""
    xs = [100 * l for l in levels]
    ends = {}
    for s in S.SYSTEMS:
        ys = [series[s][l] for l in levels]
        ax.plot(xs, ys, color=COLOUR[s], lw=2.6, marker="o", ms=6, solid_capstyle="round", zorder=3)
        ends[s] = ys[-1]
    lo, hi = min(ends.values()), max(max(series[s_][l] for l in levels) for s_ in S.SYSTEMS)
    lo = min(min(series[s_][l] for l in levels) for s_ in S.SYSTEMS)
    pad = 0.04 * (hi - lo)
    ax.set_ylim(lo - pad, hi + pad)
    names = sorted(ends, key=ends.get)
    pos = [ends[n] for n in names]
    gap = 0.058 * (hi - lo + 2 * pad)
    for _ in range(200):                                       # spread crowded end labels apart in both directions
        moved = False
        for i in range(1, len(pos)):
            if pos[i] - pos[i - 1] < gap - 1e-9:
                d = (gap - (pos[i] - pos[i - 1])) / 2
                pos[i] += d
                pos[i - 1] -= d
                moved = True
        if not moved:
            break
    for n, y in zip(names, pos):
        ax.annotate(S.SHORT[n], (xs[-1], ends[n]), xytext=(xs[-1] + 4, y), textcoords="data", color=COLOUR[n], va="center", fontsize=11, fontweight="bold",
                    arrowprops=dict(arrowstyle="-", color=COLOUR[n], lw=0.9, alpha=0.5, shrinkA=0, shrinkB=3))
    ax.set_xlim(-2, xs[-1] + 28)
    ax.set_xticks(xs, [f"{x:.0f}%" for x in xs])
    ax.yaxis.set_major_formatter(lambda v, _: f"{v * 100:.0f}%")
    ax.set_xlabel("share of voters who vote tactically")
    ax.set_ylabel("voter satisfaction")


def heat(ax, M: np.ndarray, rows: list[str], cols: list[str], fmt="{:.0%}", vmin=None, vmax=None, bold_max_col=False) -> None:
    vmin = M.min() if vmin is None else vmin
    vmax = M.max() if vmax is None else vmax
    ax.imshow(M, cmap=_cmap(), vmin=vmin, vmax=vmax, aspect="auto")
    _clean(ax)
    ax.set_xticks(range(len(cols)), cols, fontsize=10.5)
    ax.xaxis.tick_bottom()
    ax.set_yticks(range(len(rows)), rows, fontsize=11)
    for i in range(M.shape[0]):
        for j in range(M.shape[1]):
            v = M[i, j]
            f = (v - vmin) / (vmax - vmin + 1e-12)
            top = bold_max_col and abs(v - M[:, j].max()) < 1e-12
            ax.text(j, i, "" if np.isnan(v) else fmt.format(v), ha="center", va="center", fontsize=11, color=_text_on(f),
                    fontweight="bold" if top else "normal")
    ax.set_xticks(np.arange(-.5, M.shape[1], 1), minor=True)
    ax.set_yticks(np.arange(-.5, M.shape[0], 1), minor=True)
    ax.grid(which="minor", color="white", lw=2)
    ax.tick_params(which="minor", length=0)


def rank_grid(ax, ranks: np.ndarray, configs: list[str]) -> None:
    """Rank (1 = best) of each system under each assumption set."""
    n = len(S.SYSTEMS)
    ax.imshow(n + 1 - ranks, cmap=_cmap(), vmin=1, vmax=n, aspect="auto")
    _clean(ax)
    ax.set_xticks(range(len(configs)), configs, fontsize=9.5, rotation=0)
    ax.xaxis.tick_bottom()
    ax.set_yticks(range(n), [S.LABELS[s] for s in S.SYSTEMS], fontsize=11)
    for i in range(n):
        for j in range(ranks.shape[1]):
            r = ranks[i, j]
            ax.text(j, i, f"{int(r)}", ha="center", va="center", fontsize=12, fontweight="bold" if r <= 3 else "normal",
                    color="white" if r <= 3 else INK)
    ax.set_xticks(np.arange(-.5, ranks.shape[1], 1), minor=True)
    ax.set_yticks(np.arange(-.5, n, 1), minor=True)
    ax.grid(which="minor", color="white", lw=2)
    ax.tick_params(which="minor", length=0)


def share_bars(ax, values: dict, fmt="{:.0%}") -> None:
    order = sorted(S.SYSTEMS, key=lambda s: values[s])
    for i, s in enumerate(order):
        ax.barh(i, values[s], color=COLOUR[s], height=0.62)
        ax.text(values[s] + 0.01, i, fmt.format(values[s]), va="center", fontsize=11.5, fontweight="bold", color=INK)
    ax.set_yticks(range(len(order)), [S.LABELS[s] for s in order], fontsize=11.5)
    ax.set_xlim(0, max(max(values.values()) * 1.18, 0.1))
    ax.xaxis.set_major_formatter(lambda v, _: f"{v * 100:.0f}%")
    ax.grid(axis="x", color=GRID)
    ax.grid(axis="y", visible=False)


def convergence(ax, curves: dict, target: float) -> None:
    for name, pts in curves.items():
        n, hw = zip(*[(a, b) for a, b in pts if np.isfinite(b)])
        ax.plot(n, np.array(hw) * 100, lw=2.2, label=name)
    ax.axhline(target * 100, color=MUTED, ls="--", lw=1.4)
    ax.text(ax.get_xlim()[1], target * 100, "target ", ha="right", va="bottom", fontsize=10, color=MUTED)
    ax.set_yscale("log")
    ax.set_xlabel("elections simulated")
    ax.set_ylabel("worst 95% interval, points of satisfaction")
    ax.yaxis.set_major_formatter(lambda v, _: f"±{v:g}")
    ax.legend(loc="upper right", fontsize=9.5, labelcolor=INK)
