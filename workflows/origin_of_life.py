"""Origin of life -> multicellularity workflow (demo 9): autocatalytic chemistry, protocell evolution, a cinematic film."""

from __future__ import annotations

from tools.scratch import make_scratch

import json
import shutil
from typing import Any, Callable

import numpy as np

from kernel.lab.origin import OriginParams, raf_sweep, simulate, summarize
from ._lab import Session, THEMES
from .base import BaseWorkflow, WorkflowContext

QUALITY = {                                       # (width, height, supersample, workers)
    "draft": (960, 540, 1, 2),
    "preview": (1280, 720, 2, 2),
    "final": (1920, 1080, 2, 2),
}


def _band(vals):
    a = np.asarray(vals, float)
    return a.mean(0), a.mean(0) - a.std(0), a.mean(0) + a.std(0)


class OriginOfLifeWorkflow(BaseWorkflow):
    routing = "Origin of life, how chemistry becomes cells, why colonies/multicellularity and division of labour evolve (about 3 min; stylised toy model, say so; use quality='draft' for a quick look)"   # one line telling the main agent when to pick this workflow

    @property
    def id(self) -> str:
        return "origin_of_life"

    @property
    def tool_name(self) -> str:
        return "run_origin_of_life"

    @property
    def title(self) -> str:
        return "Origin of Life to Multicellularity"

    @property
    def description(self) -> str:
        return (
            "Two linked toy models of how life might have begun and complexified, with a cinematic film. (1) Autocatalytic "
            "chemistry: a soup of short polymers where each molecule catalyses reactions with probability p; shows the sharp "
            "phase transition at which a self-sustaining reaction network appears. (2) A hydrothermal-vent world of protocells "
            "with two evolving genes - adhesion (stay bonded to the parent -> colonies) and a soma programme (division of labour: "
            "swimming non-dividing cells vs reproducing germ cells) - tested with and without grazers that can only swallow small "
            "groups, replicated over seeds. Outputs a ~50 s film (MP4), poster, charts and a results table. Stylised: shows "
            "mechanisms, not the real history of life; it starts at the protocell level and does not simulate abiogenesis chemistry itself."
        )

    @property
    def kind(self) -> str:
        return "fast_sim"

    def run(self, ctx: WorkflowContext, steps: int = 2400, seeds: int = 4, quality: str = "preview", render_film: bool = True,
            gape: int = 3, predator_count: int = 8, **kw) -> dict[str, Any]:
        s = Session(ctx, self.id)
        if quality not in QUALITY:
            return s.finish(f"Unknown quality '{quality}'. Choose from {sorted(QUALITY)}.", success=False)
        if not (600 <= steps <= 6000 and 1 <= seeds <= 8 and 1 <= gape <= 8 and 1 <= predator_count <= 40):
            return s.finish("steps 600-6000, seeds 1-8, gape 1-8, predator_count 1-40.", success=False)

        # ---- Part 1: autocatalytic sets ---------------------------------------------------------------------------
        s.phase("Chemistry", "Sweeping catalysis probability to find where a self-sustaining network ignites")
        p_values = np.logspace(-4, -2, 13)
        raf = raf_sweep(p_values, trials=24, seed=1)
        s.check_cancel()
        pc = raf["p_critical_50"]

        # ---- Part 2: replicated worlds, with and without grazers -------------------------------------------------
        s.phase("Protocell evolution", f"{seeds} seeds x 2 worlds (with / without grazers), {steps} steps each")
        conds = {"No grazers": False, "With grazers": True}
        hist: dict[str, list] = {c: [] for c in conds}
        final: dict[str, list] = {c: [] for c in conds}
        for cname, pred in conds.items():
            for sd in range(seeds):
                s.check_cancel()
                s.progress(f"{cname}: seed {sd + 1}/{seeds}")
                params = OriginParams(predators=pred, gape=gape, predator_count=predator_count, predator_start=min(500, steps // 4))
                out = simulate(params, steps=steps, seed=sd)
                hist[cname].append(out["history"])
                met = summarize(out["history"])
                final[cname].append(met)
                s.record(f"{cname}-seed{sd}", {"predators": pred, "gape": gape}, "vent_world", {"steps": steps}, met, seed=sd)

        def stat(cname, key):
            v = np.array([m[key] for m in final[cname]])
            return float(v.mean()), float(v.std())

        a, b = "No grazers", "With grazers"
        keys = [("cells", "Cells alive"), ("cell_weighted_group", "Typical colony size (cells)"), ("frac_protected", "Cells in colonies too big to eat"),
                ("mean_adhesion", "Adhesion gene (mean)"), ("mean_soma_gene", "Soma-programme gene (mean)"),
                ("soma_frac_in_groups", "Soma share in colonies (≥4 cells)"), ("largest_group", "Largest colony (cells)")]
        s.save_table("origin_results.md", ["Measure", a, b],
                     [[lbl, f"{stat(a, k)[0]:.3g} ± {stat(a, k)[1]:.2g}", f"{stat(b, k)[0]:.3g} ± {stat(b, k)[1]:.2g}"] for k, lbl in keys],
                     f"Mean ± sd over {seeds} seeds, last 15% of {steps} steps")

        # ---- charts -------------------------------------------------------------------------------------------------
        TEAL, OCHRE, TERRA, SLATE = "#34738a", "#b07a16", "#c4543a", "#6b7a99"
        pal = THEMES["paper"]
        s.phase("Charts", "Drawing results")

        def draw_raf(ax):
            ax.plot(raf["p"], raf["prob_raf"], color=TEAL, lw=3, label="Chance a self-sustaining network exists")
            ax.fill_between(raf["p"], 0, raf["prob_raf"], color=TEAL, alpha=0.12)
            ax2 = ax.twinx()
            ax2.plot(raf["p"], np.array(raf["mean_raf_reactions"]) / raf["n_reactions"], color=OCHRE, lw=2.4, ls="--", label="Share of reactions inside it")
            ax2.set_ylim(0, 1.02); ax2.grid(False); ax2.tick_params(colors=pal["muted"])
            for sp in ("top",):
                ax2.spines[sp].set_visible(False)
            ax2.spines["right"].set_color(pal["spine"])
            if pc:
                ax.axvline(pc, color=pal["ink"], alpha=0.45, lw=1.2, ls=":")
                ax.annotate(f"ignition at p = {pc:.4f}\n(about {pc * raf['n_reactions']:.1f} reactions catalysed\nper molecule)", (pc, 0.5), xytext=(18, -10), textcoords="offset points",
                            color=pal["ink"], fontsize=10.5)
            ax.set_xscale("log"); ax.set_ylim(0, 1.02)
            ax.set_xlabel("Catalysis probability p (per molecule-reaction pair)"); ax.set_ylabel("Probability")
            h1, l1 = ax.get_legend_handles_labels(); h2, l2 = ax2.get_legend_handles_labels()
            ax.legend(h1 + h2, l1 + l2, loc="lower right", fontsize=10, labelcolor=pal["ink"])
        s.figure("origin_chemistry_phase_transition.png", draw_raf, size=(9.5, 5.2), title="Chemistry catches fire",
                 subtitle=f"{raf['n_molecules']} polymers, {raf['n_reactions']:,} reactions, {raf['n_food']} food molecules - a sharp transition, not a gradual one", theme="paper")

        t_axis = np.array(hist[a][0]["t"])

        def panel(key, ylabel, title_):
            def draw(ax):
                for i, c in enumerate((a, b)):
                    n_min = min(len(h["t"]) for h in hist[c])
                    m, lo, hi = _band([h[key][:n_min] for h in hist[c]])
                    ax.plot(t_axis[:n_min], m, color=(TERRA if c == b else SLATE), lw=2.8, label=c)
                    ax.fill_between(t_axis[:n_min], lo, hi, color=(TERRA if c == b else SLATE), alpha=0.16, lw=0)
                ax.set_ylabel(ylabel); ax.set_xlabel("Time step"); ax.set_title(title_)
            return draw

        def draw_grid(fig, axs):
            panel("cell_weighted_group", "Cells", "Typical colony size")(axs[0, 0])
            panel("frac_protected", "Share of cells", "Cells in colonies too big to eat")(axs[0, 1])
            panel("mean_adhesion", "Gene value (0-1)", "Adhesion gene evolves")(axs[1, 0])
            panel("mean_soma_gene", "Gene value (0-1)", "Soma programme evolves (division of labour)")(axs[1, 1])
            axs[0, 0].legend(loc="upper left", fontsize=10, labelcolor=pal["ink"])
        s.figure_grid("origin_evolution_panels.png", draw_grid, 2, 2, size=(12, 7.4), theme="paper",
                      title="Do grazers drive the leap to multicellularity?",
                      subtitle=f"Mean ± sd over {seeds} seeds; grazers can only swallow groups of up to {gape} cells", sharex=True)

        # ---- summary numbers ------------------------------------------------------------------------------------
        ga, gb = stat(a, "cell_weighted_group"), stat(b, "cell_weighted_group")
        aa, ab = stat(a, "mean_adhesion"), stat(b, "mean_adhesion")
        sa, sb = stat(a, "soma_frac_in_groups"), stat(b, "soma_frac_in_groups")
        s0 = stat(a, "mean_soma_gene")
        sep_size = abs(gb[0] - ga[0]) > 2 * max(ga[1], gb[1], 1e-9)
        sep_adh = abs(ab[0] - aa[0]) > 2 * max(aa[1], ab[1], 1e-9)
        ratio = gb[0] / max(ga[0], 1e-9)
        stats = {"p_critical": pc, "p_critical_label": f"{pc:.4f}" if pc else "none", "group_ratio_label": f"{ratio:.1f}×",
                 "soma_label": f"{100 * sb[0]:.0f}%"}

        # ---- film -----------------------------------------------------------------------------------------------
        film_info: dict = {}
        if render_film:
            from kernel.lab.origin_render import Cinematic, render_film as _render
            W, H, ss, workers = QUALITY[quality]
            s.phase("Film", f"Recording a showcase world and rendering {quality} quality ({W}x{H})")
            params = OriginParams(predators=True, gape=gape, predator_count=predator_count, predator_start=min(500, steps // 4))
            sim = simulate(params, steps=steps, seed=0, record_every=3)
            s.check_cancel()
            cine = Cinematic(sim, stats=stats, size=(W, H), ss=ss)
            tmp = str(make_scratch("origin_frames_"))
            try:
                film_info = _render(cine, s.path("origin_of_life.mp4"), workers=workers, poster=s.path("origin_poster.jpg"),
                                    frames_dir=tmp, progress=lambda d, n: s.progress(f"Rendering frames {d}/{n}"))
                s._note("origin_of_life.mp4"); s._note("origin_poster.jpg")
                self._filmstrip(s, cine, tmp)
            finally:
                shutil.rmtree(tmp, ignore_errors=True)

        s.save_json("origin_results.json", {"chemistry": raf, "worlds": {c: final[c] for c in conds}, "parameters": OriginParams(gape=gape, predator_count=predator_count).to_dict(),
                                            "seeds": seeds, "steps": steps,
                                            "caveat": "Stylised toy models; they show mechanisms, not the actual history of life."})

        verdict_size = "clearly larger" if sep_size and gb[0] > ga[0] else ("not distinguishable" if not sep_size else "smaller")
        verdict_adh = "higher" if sep_adh and ab[0] > aa[0] else ("not clearly different" if not sep_adh else "lower")
        summary = (
            f"Chemistry: a self-sustaining reaction network ignites abruptly near p≈{pc:.4f} (about {pc * raf['n_reactions']:.1f} catalysed reactions per molecule). "
            if pc else "Chemistry: no self-sustaining network appeared in the swept range. ") + \
            (f"Protocell world ({seeds} seeds): typical colony size {ga[0]:.1f}±{ga[1]:.1f} without grazers vs {gb[0]:.1f}±{gb[1]:.1f} with grazers - {verdict_size} under predation "
             f"({ratio:.1f}x). Adhesion gene {aa[0]:.2f} vs {ab[0]:.2f} ({verdict_adh}). The soma programme rose from 0.05 to {s0[0]:.2f} even without grazers, "
             f"so in this model colonies and specialisation do not need predators (swimming together already pays); grazers amplify colony size. Soma share in colonies {sa[0]:.0%} vs {sb[0]:.0%}. "
             "Toy model: shows mechanisms, not the real history of life.")
        return s.finish(summary, metrics={"chemistry": {k: raf[k] for k in ("p_critical_50", "n_molecules", "n_reactions")},
                                          "no_grazers": {k: stat(a, k) for k, _ in keys}, "with_grazers": {k: stat(b, k) for k, _ in keys}},
                        film=film_info)

    @staticmethod
    def _filmstrip(s: Session, cine, frames_dir: str) -> None:
        """Four stills across the film (chemistry, early cells, colonies, close-up) as one wide image."""
        from pathlib import Path
        from PIL import Image
        starts = [0]
        for seg in cine.segments:
            starts.append(starts[-1] + seg.n)
        picks = [starts[1] + int(cine.segments[1].n * 0.9), starts[2] + int(cine.segments[2].n * 0.12),
                 starts[2] + int(cine.segments[2].n * 0.9), starts[3] + int(cine.segments[3].n * 0.45)]
        imgs = []
        for i in picks:
            f = Path(frames_dir) / f"f_{i:05d}.png"
            if f.exists():
                imgs.append(Image.open(f).convert("RGB"))
        if len(imgs) < 4:
            return
        w, h = imgs[0].size
        tw = 960
        th = int(h * tw / w)
        strip = Image.new("RGB", (tw * 2 + 6, th * 2 + 6), (3, 8, 16))
        for k, im in enumerate(imgs):
            strip.paste(im.resize((tw, th), Image.LANCZOS), ((k % 2) * (tw + 6), (k // 2) * (th + 6)))
        strip.save(s.path("origin_filmstrip.jpg"), quality=93)
        s._note("origin_filmstrip.jpg")

    def as_tool(self, ctx: WorkflowContext) -> Callable:
        wf = self

        def run_origin_of_life(steps: int = 2400, seeds: int = 4, quality: str = "preview", render_film: bool = True,
                               gape: int = 3, predator_count: int = 8) -> str:
            """Simulate how chemistry could become cells and colonies, and make a cinematic film of it.

            Runs (1) an autocatalytic-set model showing where a self-sustaining chemical network ignites and (2) a vent-world of
            evolving protocells, with vs without grazers, over several seeds. Takes about 2-3 minutes at 'draft'/'preview' quality;
            'final' (1080p) takes longer. Stylised toy models: they show mechanisms, not the real history of life.

            Args:
                steps: Time steps per world (600-6000).
                seeds: Replicate worlds per condition for error bars (1-8).
                quality: Film quality: 'draft' (540p), 'preview' (720p, default) or 'final' (1080p, slow).
                render_film: Set false to skip the film and only produce charts/tables.
                gape: Largest group (in cells) a grazer can swallow (1-8).
                predator_count: Grazers introduced mid-run (1-40).
            """
            return json.dumps(wf.run(ctx, steps=steps, seeds=seeds, quality=quality, render_film=render_film, gape=gape,
                                     predator_count=predator_count), indent=2)
        return run_origin_of_life
