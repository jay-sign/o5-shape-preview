"""Figures in the same language as the stills: warm paper, hairlines, direct labels, no legends, no boxes."""
from __future__ import annotations

from typing import Optional

import numpy as np

from . import theme
from .brain import DIR_NAMES


def _mpl(theme_name):
    import matplotlib
    matplotlib.use("Agg", force=False)
    import matplotlib.pyplot as plt
    from matplotlib import font_manager as fm
    tk = dict(theme.tokens(theme_name))
    if theme_name == "light": tk["bg"] = "#FFFFFF"      # PNG charts sit on white report cards and slides, not on the replay's warm paper
    have = {f.name for f in fm.fontManager.ttflist}
    family = next((f for f in theme.SANS if f in have), "sans-serif")
    plt.rcParams.update({
        "figure.facecolor": tk["bg"], "axes.facecolor": tk["bg"], "savefig.facecolor": tk["bg"],
        "axes.edgecolor": tk["hair"], "axes.labelcolor": tk["mute"], "xtick.color": tk["mute"], "ytick.color": tk["mute"],
        "text.color": tk["ink"], "axes.spines.top": False, "axes.spines.right": False, "axes.spines.left": False,
        "axes.linewidth": 0.8, "font.family": [family], "font.size": 9, "axes.titlesize": 11.5, "axes.titleweight": "semibold",
        "axes.titlelocation": "left", "axes.titlepad": 14, "axes.grid": True, "axes.grid.axis": "y", "grid.color": tk["hair"],
        "grid.linewidth": 0.8, "axes.axisbelow": True, "xtick.major.size": 0, "ytick.major.size": 0,
        "xtick.major.pad": 6, "ytick.major.pad": 6, "lines.solid_capstyle": "round", "lines.solid_joinstyle": "round"})
    return plt, tk


def _finish(fig, path, dpi=220):
    if path:
        fig.savefig(path, dpi=dpi, bbox_inches="tight", pad_inches=0.3)
    return fig


def _sub(ax, text, tk):
    title = ax.get_title(loc="left") or ax.get_title()
    if title:                                       # leave room so the subtitle never sits on the title
        ax.set_title(title, loc="left", pad=26)
    ax.text(0, 1.04, text, transform=ax.transAxes, fontsize=8.5, color=tk["mute"], va="bottom")


def _apply_axes_header(ax, tk, title: Optional[str], subtitle: Optional[str],
                       default_title: str = "", default_subtitle: Optional[str] = None):
    head = default_title if title is None else title
    sub = default_subtitle if subtitle is None else subtitle
    if head:
        ax.set_title(head, loc="left")
    if sub:
        _sub(ax, sub, tk)


def _apply_figure_header(fig, tk, title: Optional[str], subtitle: Optional[str]) -> Optional[float]:
    if not title and not subtitle:
        return None
    h = fig.get_figheight()
    if title:
        fig.text(.02, 1 - .25 / h, title, fontsize=13, weight="semibold", color=tk["ink"], va="center", ha="left")
    if subtitle:
        y = 1 - (.55 if title else .28) / h
        fig.text(.02, y, subtitle, fontsize=8.5, color=tk["mute"], va="center", ha="left")
    pad = (.82 if (title and subtitle) else .52) / h
    return max(0.72, 1 - pad)


# ---------------------------------------------------------------------------------------- progress
def _progress(ax, exp, tk):
    sp = [s for s in exp.world.species_list if s.requirements]
    if not exp.history or not sp:
        ax.text(.5, .5, "train first" if sp else "no requirements to measure", ha="center", transform=ax.transAxes, color=tk["mute"])
        ax.set_axis_off(); return
    xs = np.arange(1, len(exp.history) + 1)
    ax.set_ylim(-4, 106); ax.set_xlim(1, max(2, xs[-1]))
    ax.set_yticks([0, 50, 100]); ax.set_yticklabels(["0", "50", "100%"])
    for s in sp:
        y = np.array([g[s].success for g in exp.history])
        ax.plot(xs, y, color=s.color, lw=2.2, zorder=3)
        if len(sp) == 1: ax.fill_between(xs, 0, y, color=s.color, alpha=.10, lw=0)
        ax.plot([xs[0]], [y[0]], "o", color=tk["bg"], mec=s.color, mew=1.6, ms=5.5, zorder=4)
        ax.plot([xs[-1]], [y[-1]], "o", color=s.color, ms=6, zorder=4)
        ax.annotate(f"{s.name}  {y[-1]:.0f}%", (xs[-1], y[-1]), xytext=(10, 0), textcoords="offset points", va="center", color=s.color, fontsize=9.5, weight="semibold")
        h = [i + 1 for i, g in enumerate(exp.history) if g[s].helped]
        if h:   # where nobody qualified and the closest agents were allowed to breed
            ax.plot(h, [-4] * len(h), "|", color=s.color, alpha=.55, ms=5, mew=1.2, clip_on=False, zorder=2)
    ax.set_xlabel("generation", labelpad=8)


def plot_progress(exp, path: Optional[str] = None, *, theme_name: str = "light", size=(6.6, 3.3),
                  title: Optional[str] = None, subtitle: Optional[str] = None):
    """Share of each species meeting its requirements. Open circle = first generation. Ticks along the
    bottom mark generations where too few qualified and the closest agents were let through."""
    plt, tk = _mpl(theme_name)
    fig, ax = plt.subplots(figsize=size)
    _progress(ax, exp, tk)
    _apply_axes_header(ax, tk, title, subtitle, default_title="Learning curve",
                       default_subtitle="share of agents meeting their requirements")
    fig.subplots_adjust(right=.78)
    return _finish(fig, path)


# ---------------------------------------------------------------------------------------- brain
def _importance(exp, g, spec):
    """How strongly each input can move the first hidden layer, a plain proxy for what the brain attends to."""
    from .models import MLP
    if isinstance(spec.model, MLP) and spec.model.hidden:
        ni, no = spec.sizes[0], spec.sizes[1]
        w = np.abs(g[:ni * no].reshape(no, ni)).sum(0)
    else:
        w = spec.sensitivity(g)
    names = spec.in_names
    groups: dict = {}
    for k, n in enumerate(names):                  # fold the 8 feeler directions of one thing into one row
        if n.startswith("feel "):
            lab = "sees " + n.split(" ", 2)[2]
        elif n.startswith(("way to ", "nearest ")):
            lab = n.rsplit(" ", 1)[0] if n.endswith((" x", " y")) else n
        else:
            lab = n
        if n.endswith("closeness") or " closeness to " in n: lab = n
        groups[lab] = groups.get(lab, 0) + w[k]
    items = [(k, v) for k, v in groups.items() if k not in ("bias",)]
    items.sort(key=lambda t: -t[1])
    return items


def _brain_panels(exp, gen, sp, tk, axa, axb):
    spec = exp.spec
    g = exp.history[gen][sp].champion if exp.history else spec.random_genomes(1, exp.rng)[0]
    items = _importance(exp, g, spec)[:9]
    mx = max(v for _, v in items) or 1
    ys = np.arange(len(items))[::-1]
    for y, (k, v) in zip(ys, items):
        col = sp.color if k.startswith(("sees", "way", "nearest", "closeness")) else tk["mute"]
        x0, x1 = .56, .56 + .44 * v / mx
        axa.plot([x0, 1.0], [y, y], color=tk["hair"], lw=1, solid_capstyle="round", zorder=1)
        axa.plot([x0, x1], [y, y], color=col, lw=2, solid_capstyle="round", zorder=2)
        axa.plot([x1], [y], "o", color=col, ms=5.5, zorder=3)
        axa.text(0, y, k.replace("closeness to","near"), ha="left", va="center", fontsize=8.5, color=tk["ink"])
    axa.set_xlim(0, 1.02); axa.set_ylim(-.8, len(items) - .2); axa.axis("off")
    # skeleton: strongest connection per node only, so the structure reads at a glance
    from .models import MLP
    if not (isinstance(spec.model, MLP) and spec.model.hidden):
        axb.axis("off")
        axb.text(0, .62, spec.model.name, fontsize=13, weight="semibold", color=tk["ink"], transform=axb.transAxes)
        axb.text(0, .5, f"{spec.n_in} senses → {spec.n_out} actions", fontsize=9.5, color=tk["mute"], transform=axb.transAxes)
        axb.text(0, .42, f"{spec.glen} evolved parameters", fontsize=9.5, color=tk["mute"], transform=axb.transAxes)
        return
    L = spec.sizes
    cols = [min(n, 12) for n in L]
    pos = [[(l / (len(L) - 1), 1 - (.5 if c == 1 else i / (c - 1))) for i in range(c)] for l, c in enumerate(cols)]
    off = 0
    for l in range(1, len(L)):
        ni, no = L[l - 1], L[l]
        Wm = g[off:off + ni * no].reshape(no, ni)
        for j in range(min(no, cols[l])):
            top = np.argsort(-np.abs(Wm[j, :cols[l - 1]]))[:3]
            for i in top:
                w = Wm[j, i]
                axb.plot([pos[l - 1][i][0], pos[l][j][0]], [pos[l - 1][i][1], pos[l][j][1]], color=sp.color if w > 0 else "#E2552D",
                         alpha=min(.85, .25 + abs(w) * .3), lw=.8 + min(1.4, abs(w) * .5))
        off += no * (ni + 1)
    for l, col in enumerate(pos):
        for (x, y) in col: axb.plot([x], [y], "o", ms=4.2, color=tk["paper"], mec=tk["mute"], mew=1, zorder=3)
    for (x, y), n in zip(pos[-1], spec.out_names): axb.text(x + .04, y, n, va="center", fontsize=8.5, color=tk["ink"])
    axb.set_xlim(-.04, 1.35); axb.set_ylim(-.08, 1.08); axb.axis("off")
    axb.text(0, -.12, f"{' → '.join(map(str, L))}   {spec.glen} weights", fontsize=8, color=tk["mute"], transform=axb.transAxes)


def plot_brain(exp, path=None, gen: int = -1, species=None, *, theme_name: str = "light", size=(9.2, 3.8),
               title: Optional[str] = None, subtitle: Optional[str] = None):
    """What a champion attends to (left) and the strongest wiring that carries it to a decision (right)."""
    plt, tk = _mpl(theme_name)
    sp = species or exp.world.species_list[0]
    fig, (a, b) = plt.subplots(1, 2, figsize=size, gridspec_kw=dict(width_ratios=[1.35, 1], wspace=.08))
    _brain_panels(exp, gen, sp, tk, a, b)
    _apply_axes_header(a, tk, title, subtitle, default_title=f"{sp.name}: what the champion pays attention to")
    return _finish(fig, path)


# ---------------------------------------------------------------------------------------- open-ended
def plot_open(exp, path=None, *, theme_name: str = "light", size=(6.6, 4.6),
              title: Optional[str] = None, subtitle: Optional[str] = None):
    """Population and average lifespan over time for an open-ended run."""
    plt, tk = _mpl(theme_name)
    sim = exp.last_open
    fig, (a, b) = plt.subplots(2, 1, figsize=size, sharex=True, gridspec_kw=dict(height_ratios=[1.3, 1], hspace=.5))
    if not sim or not sim.log:
        a.text(.5, .5, "run_open() first", ha="center", transform=a.transAxes, color=tk["mute"]); return _finish(fig, path)
    t = [e["t"] for e in sim.log]
    for s in exp.world.species_list:
        n = [e["n"][s.id] for e in sim.log]
        life = [np.nan if e["life"][s.id] is None else e["life"][s.id] for e in sim.log]
        a.plot(t, n, color=s.color, lw=2.2); b.plot(t, life, color=s.color, lw=2.2)
        a.annotate(s.name, (t[-1], n[-1]), xytext=(9, 0), textcoords="offset points", va="center", color=s.color, fontsize=9.5, weight="semibold")
    _apply_axes_header(a, tk, title, subtitle, default_title="Population")
    b.set_title("Average lifespan, in steps"); b.set_xlabel("step", labelpad=8)
    fig.subplots_adjust(right=.82)
    return _finish(fig, path)


# ---------------------------------------------------------------------------------------- report
def report(exp, path: Optional[str] = None, *, gen: int = -1, theme_name: str = "light", title: Optional[str] = None,
           steps: int = 100, benchmark: bool = True):
    """One image that tells the whole story: the world, the learning curve, the brain, the before/after."""
    plt, tk = _mpl(theme_name)
    from .render import render_sim
    sim = exp.simulate(gen)
    for _ in range(steps): sim.step()
    still = np.asarray(render_sim(sim, theme_name=theme_name, scale=22, legend=True, highlight=True))
    fig = plt.figure(figsize=(14, 7.6))
    gs = fig.add_gridspec(2, 2, width_ratios=[1.55, 1], height_ratios=[1, 1], left=.04, right=.97, top=.84, bottom=.07, wspace=.12, hspace=.55)
    ax = fig.add_subplot(gs[:, 0]); ax.imshow(still); ax.axis("off")
    ax2 = fig.add_subplot(gs[0, 1]); _progress(ax2, exp, tk); ax2.set_title("Learning curve", fontsize=10.5)
    inner = gs[1, 1].subgridspec(1, 2, width_ratios=[1.35, 1], wspace=.08)
    a, b = fig.add_subplot(inner[0]), fig.add_subplot(inner[1])
    sp0 = next((s for s in exp.world.species_list if s.requirements), exp.world.species_list[0])
    if exp.history: _brain_panels(exp, gen, sp0, tk, a, b)
    else: a.axis("off"); b.axis("off")
    a.set_title(f"What {sp0.name} attends to", loc="left", fontsize=10.5)
    fig.text(.04, .93, title or "evolab", fontsize=20, weight="semibold", color=tk["ink"])
    n = len(exp.history)
    meta = f"{n} generations · {sum(s.count for s in exp.world.species_list)} agents · brain {exp.spec.describe()} · {exp.steps} steps per life"
    fig.text(.04, .895, meta, fontsize=9.5, color=tk["mute"])
    if benchmark and exp.history and any(s.requirements for s in exp.world.species_list):
        b_ = exp.benchmark(agents=30, points=2)
        first, last = b_["untrained"], b_["champions"]
        txt = "     ".join(f"{k} {first[k]:.0f}% → {last[k]:.0f}%" for k in first)
        fig.text(.97, .93, txt, fontsize=11, color=tk["ink"], ha="right", weight="semibold")
        fig.text(.97, .895, "share meeting requirements, untrained → champions", fontsize=9, color=tk["mute"], ha="right")
    return _finish(fig, path, dpi=200)


# ---------------------------------------------------------------------------------------- bodies
def _organism(ax, x, y, ph, body, color, tk, r=0.34, t=0.0, phase=0.0):
    if getattr(body, "is_morph", False):
        return _draw_body(ax, ph, body, x, y, r * 1.0, color, tk, heading=0.0, t=t, phase=phase)
    """Draw one phenotype as a vector glyph: size = body radius, speed = flagellum, sight = aura ring."""
    from matplotlib.patches import Circle
    val = {tr.kind: ph[i] for i, tr in enumerate(body.traits)}
    rng = {tr.kind: (tr.low, tr.high) for tr in body.traits}
    norm = lambda k: (val[k] - rng[k][0]) / (rng[k][1] - rng[k][0]) if k in val else 0.5
    ri = r * (val.get("size", 1.0))
    if "sight" in val:
        ax.add_patch(Circle((x, y), ri * (1.25 + 1.5 * norm("sight")), fill=False, ec=color, lw=.9, alpha=.3, zorder=2))
    if "speed" in val:
        f, L = norm("speed"), r * (1.4 + 3.2 * norm("speed"))
        u = np.linspace(0, 1, 24)
        wob = np.sin(phase - u * 7) * r * (.12 + .3 * f) * u
        ax.plot(x - (ri * .8 + L * u), y + wob, color=color, lw=1 + 2.2 * ri / r * .5, alpha=.75, solid_capstyle="round", zorder=3)
    ax.add_patch(Circle((x, y), ri, fc=color, ec=tk["bg"], lw=1.4, zorder=4))
    ax.add_patch(Circle((x + ri * .35, y + ri * .15), ri * .22, fc=tk["bg"], ec="none", alpha=.9, zorder=5))


def _morph_txt(body, ph):
    d = body.derived(ph[None])
    return [("speed", f"{d['speed'][0]:.2f}"), ("defence", f"{d['defense'][0]:.2f}"), ("sight", f"{d['sight'][0]:.1f}"),
            ("organs", f"{int(d['n_flagella'][0])}f {int(d['n_spikes'][0])}s {int(d['n_feelers'][0])}e")]


def _medoid(ph):
    return ph[int(np.argmin(((ph - np.median(ph, 0)) ** 2).sum(1)))]


def _timeline(exp, sp, points: int = 6):
    """[(label, phenotype_median)] across the run: snapshots in open mode, generations otherwise."""
    spec = exp.spec
    out = []
    sim = exp.last_open
    if exp.mode == "open" and sim is not None and sim.snaps:
        idx = np.unique(np.linspace(0, len(sim.snaps) - 1, points).round().astype(int))
        for i in idx:
            ph = sim.snaps[i]["ph"].get(sp.id)
            if ph is not None and len(ph):
                out.append((f"step {sim.snaps[i]['t']:,}", _medoid(ph) if getattr(exp.spec.body, 'is_morph', False) else np.median(ph, 0)))
    elif exp.history:
        idx = np.unique(np.linspace(0, len(exp.history) - 1, points).round().astype(int))
        for i in idx:
            out.append((f"gen {exp.history[i].gen}", np.median(spec.phenotype(exp.history[i][sp].sample), 0)))
    return out


def plot_portrait(exp, path: Optional[str] = None, *, theme_name: str = "light", points: int = 6,
                  title: Optional[str] = None, subtitle: Optional[str] = None):
    """The median individual at several moments in the run, drawn from its genes. Watch the bodies change."""
    plt, tk = _mpl(theme_name)
    body = exp.spec.body
    if not len(body):
        raise ValueError("this experiment has no body traits; pass body=pt.Body([pt.traits.size(), ...])")
    sps = exp.world.species_list
    lines = [(sp, _timeline(exp, sp, points)) for sp in sps]
    cols = max(len(l) for _, l in lines)
    X0 = -1.25
    wunits, hunits = cols + .7 - X0, 3.1
    fig, axes = plt.subplots(len(sps), 1, figsize=(1.45 * wunits + .6, 1.45 * hunits * len(sps) + 1.1), squeeze=False)
    for (sp, tl), ax in zip(lines, axes[:, 0]):
        ax.set_xlim(X0, cols + .7); ax.set_ylim(-1.6, 1.5); ax.set_aspect("equal"); ax.axis("off")
        ax.text(X0 + .05, 0, sp.name, fontsize=13, weight="bold", color=sp.color, va="center")
        for k, (lab, ph) in enumerate(tl):
            x = k + .5
            _organism(ax, x + .25, 0, ph, body, sp.color, tk, r=.26, phase=k)
            ax.text(x + .1, 1.05, lab, fontsize=11, color=tk["mute"], ha="center")
            ax.text(x + .1, -.85, ("\n".join(f"{k} {v}" for k, v in _morph_txt(body, ph)) if getattr(body, "is_morph", False) else "\n".join(f"{t.name} {ph[i]:.2f}" for i, t in enumerate(body.traits))), fontsize=10, color=tk["ink"], ha="center", va="top", linespacing=1.5)
    top = 1 - .75 / fig.get_figheight()
    fig.subplots_adjust(top=top, bottom=.01, left=.01, right=.99, hspace=0)
    default_sub = "the individual closest to the population centre" if getattr(body, "is_morph", False) else "median individual, reconstructed from its genes"
    fig.text(.02, 1 - .28 / fig.get_figheight(), title or "Bodies over time", ha="left", va="center", fontsize=17, weight="semibold", color=tk["ink"])
    sub = default_sub if subtitle is None else subtitle
    if sub:
        fig.text(.02, 1 - .55 / fig.get_figheight(), sub, fontsize=11, color=tk["mute"], va="center")
    return _finish(fig, path)


def plot_traits(exp, path: Optional[str] = None, *, theme_name: str = "light", size=None,
                title: Optional[str] = None, subtitle: Optional[str] = None):
    """Mean ± one standard deviation of every body trait, over the run. A moving band is a population adapting."""
    plt, tk = _mpl(theme_name)
    body = exp.spec.body
    if not len(body):
        raise ValueError("this experiment has no body traits")
    sps = exp.world.species_list
    fig, axes = plt.subplots(len(body), 1, figsize=size or (7.2, 1.9 * len(body) + .9), sharex=True, squeeze=False)
    sim = exp.last_open
    for j, tr in enumerate(body.traits):
        ax = axes[j, 0]
        ends = []
        for sp in sps:
            if exp.mode == "open" and sim is not None:
                xs = [e["t"] for e in sim.log if e["traits"].get(sp.id)]
                m = np.array([e["traits"][sp.id][tr.name][0] for e in sim.log if e["traits"].get(sp.id)])
                sd = np.array([e["traits"][sp.id][tr.name][1] for e in sim.log if e["traits"].get(sp.id)])
            else:
                xs = [g.gen for g in exp.history if g[sp].traits]
                m = np.array([g[sp].traits[tr.name][0] for g in exp.history if g[sp].traits])
                sd = np.array([g[sp].traits[tr.name][1] for g in exp.history if g[sp].traits])
            if not len(m): continue
            k = max(1, len(m) // 40)
            sm_ = lambda v: np.convolve(np.pad(v, (k // 2, k - 1 - k // 2), mode="edge"), np.ones(k) / k, "valid")
            m, sd = sm_(m), sm_(sd)
            ax.fill_between(xs, m - sd, m + sd, color=sp.color, alpha=.14, lw=0)
            ax.plot(xs, m, color=sp.color, lw=2)
            ends.append((float(m[-1]), xs[-1], sp))
        gap = .13 * (tr.high - tr.low)              # end labels that would overlap are pushed apart, never stacked
        placed = []
        for yv, xv, sp in sorted(ends, key=lambda e: e[0]):
            ly = yv if not placed or yv - placed[-1] >= gap else placed[-1] + gap
            placed.append(ly)
            ax.annotate(sp.name, (xv, yv), xytext=(8, 0), textcoords="offset points", va="center", color=sp.color, fontsize=9, weight="bold") if ly == yv else \
                ax.annotate(sp.name, (xv, yv), xytext=(8, (ly - yv) / (tr.high - tr.low) * 150), textcoords="offset points", va="center", color=sp.color, fontsize=9, weight="bold")
        ax.set_ylim(tr.low, tr.high); ax.set_title(f"{tr.name}" + (f" ({tr.unit})" if tr.unit else ""), fontsize=10.5)
        ax.axhline(tr.init, color=tk["mute"], lw=.8, ls=(0, (2, 3)), alpha=.7)
    axes[-1, 0].set_xlabel("step" if exp.mode == "open" else "generation", labelpad=8)
    top = _apply_figure_header(fig, tk, title, subtitle)
    fig.subplots_adjust(right=.85, hspace=.55, **({"top": top} if top else {}))
    return _finish(fig, path)


def plot_genotype(exp, genome=None, species=None, path: Optional[str] = None, *, theme_name: str = "light",
                  title: Optional[str] = None, subtitle: Optional[str] = None):
    """One agent, decoded: its body genes on top, the physical body they build below, and the trade-offs they cost."""
    plt, tk = _mpl(theme_name)
    spec, body = exp.spec, exp.spec.body
    sp = species or exp.world.species_list[0]
    if genome is None:
        genome = exp.history[-1][sp].champion if exp.history else spec.random_genomes(1, exp.rng)[0]
    genome = np.asarray(genome, np.float32)
    ph = spec.phenotype(genome[None])
    d = spec.derived(ph)
    fig = plt.figure(figsize=(7.6, 3.4))
    gs = fig.add_gridspec(1, 2, width_ratios=[1.25, 1], wspace=.15)
    a = fig.add_subplot(gs[0]); b = fig.add_subplot(gs[1])
    genes = genome[spec.n_brain:]
    ys = np.arange(len(genes))[::-1]
    for y, g, tr, v in zip(ys, genes, body.traits, ph[0]):
        a.plot([0, 1], [y, y], color=tk["hair"], lw=6, solid_capstyle="round")
        a.plot([0, g], [y, y], color=sp.color, lw=6, solid_capstyle="round")
        a.text(-.04, y, tr.name, ha="right", va="center", fontsize=10, color=tk["ink"])
        a.text(1.05, y, f"{v:.2f}{(' ' + tr.unit) if tr.unit and tr.unit != 'x' else ''}", ha="left", va="center", fontsize=10, color=tk["ink"], weight="semibold")
    a.text(0, len(genes) - .35, "genotype  (genes, 0 to 1)", fontsize=8.5, color=tk["mute"])
    a.text(1.05, len(genes) - .35, "phenotype", fontsize=8.5, color=tk["mute"])
    a.set_xlim(-.45, 1.4); a.set_ylim(-1.7, len(genes) + .2); a.axis("off")
    a.text(0, -1.1, f"brain: {spec.n_brain} evolved weights ({spec.describe()})", fontsize=8.5, color=tk["mute"])
    b.set_xlim(-2, 1.4); b.set_ylim(-1.3, 1.3); b.set_aspect("equal"); b.axis("off")
    _organism(b, .1, .2, ph[0], body, sp.color, tk, r=.4)
    b.text(-.3, -.7, f"metabolism ×{d['metab'][0]:.2f}\nenergy capacity {d['ecap'][0]:.0f}", fontsize=8.5, color=tk["mute"], ha="center", va="top", linespacing=1.6)
    fig.suptitle(title or f"{sp.name}: genotype → phenotype", x=.02, y=1.0, ha="left", fontsize=12.5, weight="semibold")
    if subtitle:
        fig.text(.02, .91, subtitle, ha="left", va="top", fontsize=8.5, color=tk["mute"])
    return _finish(fig, path)


# ------------------------------------------------------------------------------------- morphology
def _draw_body(ax, geom_ph, body, x, y, rad, color, tk, heading=0.0, t=0.0, phase=0.0):
    """Draw one Morphology organism on a matplotlib axis from its phenotype row."""
    from matplotlib.patches import Polygon, Circle
    from . import morphology as mo
    dark = theme.mix(color, tk["ink"], 0.45)
    for role, kind, data, wd in mo.paths(body.geometry(geom_ph), x, y, rad, heading, t, phase):
        if kind == "poly":
            fc = {"body": color, "spike": dark, "mouth": theme.mix(color, tk["ink"], 0.6)}[role]
            ax.add_patch(Polygon(data, closed=True, fc=fc, ec=tk["bg"] if role == "body" else "none", lw=1.1, zorder=4 if role == "body" else 5, joinstyle="round"))
        elif kind == "line":
            xs, ys = zip(*data)
            ax.plot(xs, ys, color=dark if role == "rim" else color, lw=max(.6, 1.9 * wd * rad * 14 / 0.3 * .09 * 10 / 10), alpha=.95 if role != "flagellum" else .8,
                    solid_capstyle="round", zorder=3 if role != "rim" else 6)
        else:
            xx, yy, rr = data
            ax.add_patch(Circle((xx, yy), rr, fc=tk["bg"] if role == "nucleus" else color, ec="none", alpha=.9, zorder=7 if role == "nucleus" else 3))


def _pick(ph, k, rng_seed=0):
    """k individuals spread across the population (farthest-point sampling in gene space)."""
    if len(ph) <= k: return list(range(len(ph)))
    idx = [int(np.argmin(((ph - np.median(ph, 0)) ** 2).sum(1)))]
    d = ((ph - ph[idx[0]]) ** 2).sum(1)
    while len(idx) < k:
        j = int(d.argmax()); idx.append(j); d = np.minimum(d, ((ph - ph[j]) ** 2).sum(1))
    return idx


def plot_gallery(exp, path: Optional[str] = None, *, theme_name: str = "light", n: int = 8, when=None,
                 title: Optional[str] = None, subtitle: Optional[str] = None):
    """Real individuals, side by side: the founders and the last generation. Each is an actual genome, drawn."""
    plt, tk = _mpl(theme_name)
    sim, body = exp.last_open, exp.spec.body
    if sim is None or not sim.snaps:
        raise ValueError("gallery needs an open-ended run with snapshots (exp.run_open(...))")
    rows = []
    for sp in exp.world.species_list:
        for lab, snap in (("founders", sim.snaps[0]), ("evolved", sim.snaps[-1] if when is None else sim.snaps[when])):
            ph = snap["ph"].get(sp.id)
            if ph is not None and len(ph): rows.append((sp, lab, snap["t"], ph[_pick(ph, n)]))
    fig, axes = plt.subplots(len(rows), 1, figsize=(1.15 * n + 1.8, 1.45 * len(rows) + .9), squeeze=False)
    for (sp, lab, tt, ph), ax in zip(rows, axes[:, 0]):
        ax.set_xlim(-1.7, n); ax.set_ylim(-.75, .75); ax.set_aspect("equal"); ax.axis("off")
        ax.text(-1.65, .12, sp.name, fontsize=10, weight="bold", color=sp.color, va="center")
        ax.text(-1.65, -.18, f"{lab}  ·  step {tt:,}", fontsize=8, color=tk["mute"], va="center")
        for k, row in enumerate(ph):
            _draw_body(ax, row, body, k + .35, 0, .26, sp.color, tk, heading=0.0, phase=k)
    fig.subplots_adjust(top=1 - .8 / fig.get_figheight(), bottom=.01, left=.01, right=.99, hspace=.12)
    fig.text(.02, 1 - .3 / fig.get_figheight(), title or "Who lived here", fontsize=13, weight="semibold", color=tk["ink"], va="center")
    sub = "actual individuals, decoded from their genes, all facing right" if subtitle is None else subtitle
    if sub:
        fig.text(.02, 1 - .58 / fig.get_figheight(), sub, fontsize=8.5, color=tk["mute"], va="center")
    return _finish(fig, path)


def plot_organs(exp, path: Optional[str] = None, *, theme_name: str = "light", size=None, epochs=None,
                title: Optional[str] = None, subtitle: Optional[str] = None):
    """What the bodies can do, over time: organ counts on the left, the abilities they add up to on the right."""
    plt, tk = _mpl(theme_name)
    sim = exp.last_open
    sps = exp.world.species_list
    left = [("n_flagella", "flagella per cell"), ("n_spikes", "spikes per cell"), ("n_feelers", "feelers per cell"), ("armor", "armour")]
    right = [("speed", "speed"), ("defense", "defence"), ("sight", "sight (cells)"), ("metab", "upkeep cost")]
    fig, axes = plt.subplots(4, 2, figsize=size or (10, 7.6), sharex=True)
    for r, (L, R) in enumerate(zip(left, right)):
        for c, (key, ttl) in enumerate((L, R)):
            ax = axes[r, c]; ax.set_title(ttl, fontsize=10)
            for sp in sps:
                es = [e for e in sim.log if e["morph"].get(sp.id)]
                if not es: continue
                xs = [e["t"] for e in es]; m = np.array([e["morph"][sp.id][key][0] for e in es])
                k = max(1, len(m) // 30); sm_ = lambda v: np.convolve(np.pad(v, (k // 2, k - 1 - k // 2), mode="edge"), np.ones(k) / k, "valid")
                m = sm_(m); ax.plot(xs, m, color=sp.color, lw=2)
                if c == 1 and r == 0: ax.annotate(sp.name, (xs[-1], m[-1]), xytext=(6, 0), textcoords="offset points", color=sp.color, fontsize=9, weight="bold", va="center")
            for et, el in (epochs or []):
                if et > 0:
                    ax.axvline(et, color=tk["mute"], lw=.8, ls=(0, (2, 3)), alpha=.8)
                    if r == 0: ax.text(et, ax.get_ylim()[1], " " + el, fontsize=7.5, color=tk["mute"], va="bottom")
            if r == 3: ax.set_xlabel("step", labelpad=6)
    top = _apply_figure_header(fig, tk, title, subtitle)
    fig.subplots_adjust(hspace=.7, wspace=.22, right=.93, **({"top": top} if top else {}))
    return _finish(fig, path)


def plot_tradeoffs(exp, path: Optional[str] = None, *, theme_name: str = "light", x="speed", y="defense",
                   title: Optional[str] = None, subtitle: Optional[str] = None):
    """Morphospace: each dot is one individual at one moment; pale = early, saturated = late."""
    plt, tk = _mpl(theme_name)
    sim, body = exp.last_open, exp.spec.body
    sps = exp.world.species_list
    fig, axes = plt.subplots(1, len(sps), figsize=(4.6 * len(sps), 4.2), squeeze=False)
    for sp, ax in zip(sps, axes[0]):
        ax.grid(True, axis="both"); ax.set_title(sp.name, color=sp.color, fontsize=11.5)
        T = len(sim.snaps)
        for k, snap in enumerate(sim.snaps):
            ph = snap["ph"].get(sp.id)
            if ph is None or not len(ph): continue
            d = body.derived(ph)
            ax.scatter(d[x], d[y], s=16, color=sp.color, alpha=.12 + .7 * (k / max(1, T - 1)) ** 1.5, lw=0)
        ax.set_xlabel(x); ax.set_ylabel(y)
    top = _apply_figure_header(fig, tk, title, subtitle)
    fig.subplots_adjust(wspace=.3, **({"top": top} if top else {}))
    return _finish(fig, path)


# ------------------------------------------------------------------------------------- lineages
def clade_shares(sim, sid, ref_t=None, top=8):
    """Descent of the living population from the individuals alive at ``ref_t`` (default: first record where the species exists).

    Returns ``(times, clades, share)``: ``share[c, k]`` is the fraction of the species at ``times[k]`` descended from
    clade ``c``; the last row is everything else (later immigrants). ``clades`` lists each founder uid, most successful first.
    """
    L = sim.lineage
    rec = [e for e in sim.log if e["n"].get(sid)]
    if not rec: return [], [], np.zeros((0, 0))
    ref = rec[0] if ref_t is None else min(rec, key=lambda e: abs(e["t"] - ref_t))
    founders = set(int(u) for u in ref["alive"][sid])
    memo = {}
    def root(u):
        if u in memo: return memo[u]
        seen, v = [], u
        while v not in founders and v in L and L[v][0] != -1:
            seen.append(v); v = L[v][0]
        r = v if v in founders else -1
        for s in seen + [u]: memo[s] = r
        return r
    rows = [e for e in rec if e["t"] >= ref["t"]]
    roots = [[root(int(u)) for u in e["alive"][sid]] for e in rows]
    final = {}
    for r in roots[-1]: final[r] = final.get(r, 0) + 1
    peak = {}
    for rr in roots:
        c = {}
        for r in rr: c[r] = c.get(r, 0) + 1
        for r, v in c.items(): peak[r] = max(peak.get(r, 0), v / max(1, len(rr)))
    order = sorted([r for r in peak if r != -1], key=lambda r: (-final.get(r, 0), -peak[r]))[:top]
    share = np.zeros((len(order) + 1, len(rows)))
    for k, rr in enumerate(roots):
        n = max(1, len(rr))
        for r in rr:
            share[order.index(r) if r in order else len(order), k] += 1.0 / n
    return [e["t"] for e in rows], order, share


def plot_lineages(exp, path: Optional[str] = None, *, theme_name: str = "light", ref_t=None, top: int = 10, epochs=None,
                  title: Optional[str] = None, subtitle: Optional[str] = None):
    """Who descends from whom. Each colour is one founder's family; a band that swallows the plot is a selective sweep."""
    plt, tk = _mpl(theme_name)
    sim, body = exp.last_open, exp.spec.body
    sps = [s for s in exp.world.species_list if any(e["n"].get(s.id) for e in sim.log)]
    fig, axes = plt.subplots(len(sps), 1, figsize=(9, 3.1 * len(sps) + .6), squeeze=False)
    for sp, ax in zip(sps, axes[:, 0]):
        ts, order, share = clade_shares(sim, sp.id, ref_t, top)
        if not len(ts): continue
        base = [theme.mix(sp.color, tk["bg"], .18 + .72 * i / max(1, top)) if i % 2 == 0 else theme.mix(sp.color, tk["ink"], .12 + .5 * i / max(1, top)) for i in range(len(order))]
        cols = base + [theme.mix(tk["hair"], tk["bg"], .2)]
        k = max(1, len(ts) // 60)
        sm_ = lambda v: np.convolve(np.pad(v, (k // 2, k - 1 - k // 2), mode="edge"), np.ones(k) / k, "valid")
        S = np.stack([sm_(r) for r in share]); S = S / S.sum(0, keepdims=True)
        ax.stackplot(ts, S, colors=cols, edgecolor=tk["bg"], linewidth=.6)
        ax.set_ylim(0, 1); ax.set_xlim(ts[0], ts[-1]); ax.set_yticks([0, .5, 1]); ax.set_yticklabels(["0", "half", "all"]); ax.grid(False)
        ax.set_title(sp.name, color=sp.color, loc="left")
        for et, el in (epochs or []):
            if ts[0] < et < ts[-1]:
                ax.axvline(et, color=tk["bg"], lw=1.4); ax.text(et, 1.02, " " + el, fontsize=8, color=tk["mute"], va="bottom")
        ax.set_xlabel("step", labelpad=6)
        if getattr(body, "is_morph", False):                 # the founder bodies of the biggest families, drawn beside the plot
            ins = ax.inset_axes([1.01, 0, .2, 1]); ins.axis("off"); ins.set_xlim(0, 1); ins.set_ylim(0, 1)
            top3 = [i for i in range(len(order)) if S[i, -1] > .02][:4] or [0]
            for j, i in enumerate(top3):
                ph = sim.lineage.get(order[i], (0, 0, 0, None))[3]
                y0 = 1 - (j + .5) / len(top3)
                ins.add_patch(__import__("matplotlib").patches.Rectangle((0, y0 - .1), .04, .2, fc=cols[i], ec="none"))
                if ph is not None:
                    ins.set_aspect("equal")
                    _draw_body(ins, ph, body, .5, y0, .09, sp.color, tk)
                ins.text(.97, y0, f"{S[i, -1] * 100:.0f}%", ha="right", va="center", fontsize=8.5, color=tk["mute"])
    fig.subplots_adjust(hspace=.7, right=.84, top=1 - 1.15 / fig.get_figheight())
    fig.text(.02, 1 - .25 / fig.get_figheight(), title or "Lineages", fontsize=13, weight="semibold", va="center", color=tk["ink"])
    sub = "share of each species descended from each founder; grey is every other family" if subtitle is None else subtitle
    if sub:
        fig.text(.02, 1 - .55 / fig.get_figheight(), sub, fontsize=8.5, va="center", color=tk["mute"])
    return _finish(fig, path)
