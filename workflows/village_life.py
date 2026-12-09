"""Multi-district Village Navigation & Generalisation workflow (built on evolab.village)."""

from __future__ import annotations

import json
from typing import Any, Callable

import libs_path  # noqa: F401
import numpy as np

from ._lab import PALETTE, Session
from .base import BaseWorkflow, WorkflowContext


class VillageLifeWorkflow(BaseWorkflow):
    routing = (
        "multi-district village navigation & generalization: train neural travellers across procedural villages "
        "(collect planks/rope/nails, build bridges, unlock gates, dodge carts & rivers) vs single-village memorisation, "
        "with offline 3D Three.js diorama & live 2D brain inspector HTML pages"
    )
    kit = "village"

    @property
    def id(self) -> str:
        return "village_life"

    @property
    def tool_name(self) -> str:
        return "run_village_life"

    @property
    def title(self) -> str:
        return "Village Generalisation Lab"

    @property
    def description(self) -> str:
        return (
            "Trains neural-net travellers in evolab.village across procedurally generated multi-district puzzle villages "
            "(rivers, bridges, gate keys, patrolling carts), compares training on fresh villages each generation against "
            "single-village overfitting on held-out and larger maps, and exports interactive offline 3D/2D live viewers."
        )

    @property
    def kind(self) -> str:
        return "simulation"

    def run(self, ctx: WorkflowContext, generations: int = 24, agents: int = 80, maps_per_gen: int = 3,
            steps: int = 900, n_test: int = 10, n_stress: int = 4, mode: str = "generalization",
            view: str = "3d", seed: int = 1, **kw) -> dict[str, Any]:
        s = Session(ctx, self.id)
        from kits import base as kits_base
        import kits.village  # noqa: F401
        from evolab.village import build_diorama_html, build_live_html, village_experiment, village_study_data
        from evolab.village.present import STRESS_SEEDS, TEST_SEEDS

        generations = int(generations)
        agents = int(agents)
        maps_per_gen = int(maps_per_gen)
        steps = int(steps)
        n_test = int(n_test)
        n_stress = int(n_stress)
        if (mode not in ("generalization", "single") or view not in ("3d", "2d", "both", "none")
                or not (2 <= generations <= 400) or not (16 <= agents <= 240)
                or not (1 <= maps_per_gen <= 8) or not (200 <= steps <= 1500)
                or not (1 <= n_test <= 40) or not (0 <= n_stress <= 12)):
            return s.refuse(
                "Use mode 'generalization'|'single', view '3d'|'2d'|'both'|'none', "
                "generations 2-400, agents 16-240, maps_per_gen 1-8, steps 200-1500, n_test 1-40, n_stress 0-12.",
                kit="village",
            )

        s.plan({
            "Training multi-village brains": 4.0,
            "Training single-village baseline": 3.0 if mode == "generalization" else 0.01,
            "Held-out evaluation & live viewers": 3.0,
        })

        s.phase("Training multi-village brains", f"{generations} generations x {agents} agents ({maps_per_gen} maps/gen)")
        many_exp = village_experiment(int(seed), agents=agents, steps=steps, maps_per_gen=maps_per_gen)
        many_hist = many_exp.train(generations, verbose=False)
        many_best = many_hist[-1].species[1].champion.copy()
        s.check_cancel()

        one_hist = None
        one_best = None
        if mode == "generalization":
            s.phase("Training single-village baseline", f"{generations} generations on fixed village seed 4242")
            one_exp = village_experiment(int(seed) + 101, agents=agents, steps=steps, maps_per_gen=1, fixed_seed=4242)
            one_hist = one_exp.train(generations, verbose=False)
            one_best = one_hist[-1].species[1].champion.copy()
            s.check_cancel()

        s.phase("Held-out evaluation & live viewers", f"evaluating on {n_test} unseen + {n_stress} larger villages")
        eval_agents = min(40, agents)
        study = village_study_data(
            many_exp, many_best, one_best,
            test_seeds=TEST_SEEDS[:n_test],
            stress_seeds=STRESS_SEEDS[:n_stress],
            n_eval_agents=eval_agents, steps=steps, seed=int(seed),
        )
        summary = study["summary"]

        gens_ax = [r.gen for r in many_hist]
        many_curve = [r.species[1].success for r in many_hist]

        def _plot_train(ax):
            ax.plot(gens_ax, many_curve, label="many-village training", color=PALETTE[0] if PALETTE else "#2641b5", lw=2.2)
            if one_hist is not None:
                ax.plot([r.gen for r in one_hist], [r.species[1].success for r in one_hist],
                        label="single-village training (train map)", color=PALETTE[1] if PALETTE else "#f4b266", lw=1.8, ls="--")
            ax.set_ylim(0, 102)
            ax.legend()

        s.figure("village_training.png", _plot_train,
                 title="Village Navigation Evolution (Training Finish Rate %)",
                 xlabel="generation", ylabel="travellers finishing (%)")

        labels = ["untrained"] + (["one-village"] if mode == "generalization" else []) + ["many-village"]
        keys = ["random"] + (["one"] if mode == "generalization" else []) + ["many"]
        test_vals = [summary[k]["test_mean"] for k in keys]
        larger_vals = [summary[k]["larger_mean"] for k in keys]

        def _plot_gen(ax):
            x = np.arange(len(labels))
            if n_stress > 0:
                w = 0.36
                ax.bar(x - w / 2, test_vals, width=w, label=f"held-out (72x48, n={n_test})", color=PALETTE[0] if PALETTE else "#2641b5")
                ax.bar(x + w / 2, larger_vals, width=w, label=f"larger (96x56, n={n_stress})", color=PALETTE[2] if len(PALETTE) > 2 else "#5fd3a6")
            else:
                ax.bar(x, test_vals, width=0.5, label=f"held-out (n={n_test})", color=PALETTE[0] if PALETTE else "#2641b5")
            ax.set_xticks(x)
            ax.set_xticklabels(labels)
            ax.set_ylim(0, 102)
            ax.legend()

        s.figure("village_generalisation.png", _plot_gen,
                 title="Generalisation to Unseen Villages",
                 ylabel="finish rate (%)")

        rows = [
            [lbl, round(summary[k]["test_mean"], 1), round(summary[k]["larger_mean"], 1)]
            for lbl, k in zip(labels, keys)
        ]
        s.save_table("village_summary.md", ["controller", "held-out finish %", "larger-map finish %"], rows,
                     title=f"Village Navigation Benchmark ({generations} gens, {n_test} test + {n_stress} larger)")

        viewers = []
        if view in ("3d", "both"):
            build_diorama_html(study, str(s.path("village_diorama.html")))
            s._note("village_diorama.html")
            viewers.append("village_diorama.html")
        if view in ("2d", "both"):
            build_live_html(study, str(s.path("village_live.html")))
            s._note("village_live.html")
            viewers.append("village_live.html")

        qc = kits_base.get("village").run_check({
            "many_test_pct": summary["many"]["test_mean"],
            "one_test_pct": summary["one"]["test_mean"],
            "generations": generations,
        })
        s.save_json("village_results.json", {
            "mode": mode, "generations": generations, "agents": agents, "maps_per_gen": maps_per_gen,
            "steps": steps, "n_test": n_test, "n_stress": n_stress, "summary": summary,
            "viewers": viewers, "check": qc,
        })
        s.record("village_life", {"generations": generations, "agents": agents, "maps_per_gen": maps_per_gen, "mode": mode},
                 f"{mode}_{n_test}test_{n_stress}stress", {"steps": steps},
                 {"many_test_pct": summary["many"]["test_mean"], "many_larger_pct": summary["many"]["larger_mean"],
                  "one_test_pct": summary["one"]["test_mean"], "random_test_pct": summary["random"]["test_mean"]},
                 seed=int(seed), stage="evaluation")

        many_pct = summary["many"]["test_mean"]
        one_pct = summary["one"]["test_mean"]
        s.headline([
            (f"{many_pct:.1f}%", f"many-village held-out finish ({n_test} maps)"),
            (f"{one_pct:.1f}%" if mode == "generalization" else f"{many_curve[-1]:.1f}%",
             "one-village held-out finish" if mode == "generalization" else "final train finish"),
            (f"{summary['many']['larger_mean']:.1f}%", f"larger 5-district finish ({n_stress} maps)" if n_stress else "larger skipped"),
            (f"{generations} gens", f"{agents} agents, {maps_per_gen} maps/gen"),
        ], next_steps=("Open " + " / ".join(viewers) + " to inspect the live neural port & paint hazards.") if viewers else "")
        return s.finish(
            f"Village navigation ({mode}, {generations} gens x {agents} agents): many-village held-out finish {many_pct:.1f}% "
            + (f"vs one-village {one_pct:.1f}% " if mode == "generalization" else "")
            + f"(larger {summary['many']['larger_mean']:.1f}%). "
            + (f"Interactive offline viewer(s): {', '.join(viewers)}." if viewers else ""),
            check=qc, benchmarks=summary, viewers=viewers,
        )

    def as_tool(self, ctx: WorkflowContext) -> Callable:
        wf = self

        def run_village_life(generations: int = 24, agents: int = 80, maps_per_gen: int = 3,
                             steps: int = 900, n_test: int = 10, n_stress: int = 4,
                             mode: str = "generalization", view: str = "3d", seed: int = 1) -> str:
            """Train & benchmark multi-district puzzle-village navigation and export interactive 3D/2D live viewers.

            Args:
                generations: Training generations (2-400).
                agents: Travellers per village simulation during training (16-240).
                maps_per_gen: Fresh random villages sampled each generation for many-village training (1-8).
                steps: Max simulation ticks per episode (200-1500).
                n_test: Number of held-out 72x48 test villages to evaluate (1-40).
                n_stress: Number of larger 96x56 5-district villages to evaluate (0-12).
                mode: 'generalization' (compare multi-village vs single-village) or 'single'.
                view: Interactive HTML viewer to export: '3d', '2d', 'both', or 'none'.
                seed: Random seed.
            """
            return json.dumps(wf.run(ctx, generations=generations, agents=agents, maps_per_gen=maps_per_gen,
                                     steps=steps, n_test=n_test, n_stress=n_stress,
                                     mode=mode, view=view, seed=seed), indent=2, default=str)
        return run_village_life
