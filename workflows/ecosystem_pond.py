"""Evolving pond ecosystem workflow, built on evolab's open-ended mode (energy, birth, death, hunters, evolving bodies)."""

from __future__ import annotations

import json
from typing import Any, Callable

from ._lab import Session, PALETTE
from .base import BaseWorkflow, WorkflowContext

BODIES = ("none", "traits", "morphology")


class EcosystemPondWorkflow(BaseWorkflow):
    routing = "An evolving ecosystem of cells, food and hunters where nobody sets a goal: populations rise and fall, adapt to a drought or moving food, and can evolve bodies (size, speed, sight, organs); includes a no-mutation control"
    kit = "ecosystem"   # the kit this workflow's own agent works from (playbook, references, check)

    @property
    def id(self) -> str:
        return "ecosystem_pond"

    @property
    def tool_name(self) -> str:
        return "run_ecosystem_pond"

    @property
    def title(self) -> str:
        return "Evolving Pond Ecosystem"

    @property
    def description(self) -> str:
        return (
            "Uses the evolab library in open-ended mode: cells eat algae, divide when fed and starve otherwise, hunters live on "
            "cells, and the world changes (nutrient bay moves, acid spreads, drought). Brains evolve by mutation and selection "
            "alone; bodies can evolve too (traits or full morphology with organs). Returns population curves, an evolution "
            "report, body plots and a replay, and runs a no-mutation control to show what adaptation added."
        )

    @property
    def kind(self) -> str:
        return "simulation"

    def run(self, ctx: WorkflowContext, steps: int = 12000, bodies: str = "traits", hunters: int = 8, cells: int = 110,
            control: bool = True, seed: int = 1, **kw) -> dict[str, Any]:
        s = Session(ctx, self.id)
        if bodies not in BODIES or not (1000 <= steps <= 60000) or not (0 <= hunters <= 40) or not (20 <= cells <= 160):
            return s.finish("Use bodies none|traits|morphology, steps 1000-60000, hunters 0-40, cells 20-160.", success=False)
        from kits.ecosystem.pond import build, make_body, run

        third = steps // 3
        epochs = (0, third, 2 * third)
        runs = {}
        for label, mutation in (("evolving", "normal"), *((("control", "none"),) if control else ())):
            s.phase("Simulating", f"{label} pond, {steps} steps")
            exp, parts = build(seed=seed, mutation=mutation, body=make_body(bodies) if label == "evolving" else None, hunters=hunters, cells=cells, epochs=epochs)
            sim, rows = run(exp, parts, steps, every=max(50, steps // 120), on_tick=lambda r: s.check_cancel())
            runs[label] = (exp, parts, sim, rows)
        exp, parts, sim, rows = runs["evolving"]

        s.phase("Reporting", "curves, evolution report, bodies, replay")
        def draw(ax):
            for i, (label, (_, _, _, r)) in enumerate(runs.items()):
                ax.plot([x["t"] for x in r], [x["cells"] for x in r], label=f"cells ({label})", color=PALETTE[i] if PALETTE else None)
            if hunters:
                ax.plot([x["t"] for x in rows], [x["hunters"] for x in rows], label="hunters", linestyle="--", color="#E2552D")
            for e in epochs[1:]:
                ax.axvline(e, color="#888", linewidth=0.8, linestyle=":")
            ax.legend()
        s.figure("pond_population.png", draw, title="Population over time (dotted: the world changes)", xlabel="step", ylabel="individuals")
        out = s.exp.artifacts_dir
        for name, fn in (("pond_open.png", lambda p: exp.plot_open(p)), ("pond_replay.html", lambda p: exp.replay(p, steps=300)),
                         ("pond_lab_report.html", lambda p: exp.lab_report(p, title="Evolving Pond Ecosystem", epochs=list(epochs[1:]))),
                         *((("pond_traits.png", lambda p: exp.plot_traits(p)), ("pond_bodies.png", lambda p: exp.portrait(p))) if bodies == "traits" else ()),
                         *((("pond_gallery.png", lambda p: exp.gallery(p)), ("pond_organs.png", lambda p: exp.plot_organs(p)), ("pond_tradeoffs.png", lambda p: exp.plot_tradeoffs(p))) if bodies == "morphology" else ())):
            try:
                fn(str(out / name)); s._note(name)
            except Exception as exc:
                s.progress(f"{name} skipped: {type(exc).__name__}")
        last = rows[-1]
        mean_cells = lambda r: sum(x["cells"] for x in r[-10:]) / max(1, len(r[-10:]))
        metrics = {"final_cells": last["cells"], "final_hunters": last["hunters"], "mean_cells_last10": mean_cells(rows), "mean_age": last["age"]}
        txt = f"{steps} steps with {bodies} bodies: {last['cells']} cells and {last['hunters']} hunters at the end, mean cell age {last['age']:.0f}."
        if control:
            c = runs["control"][3]
            metrics["control_mean_cells_last10"] = mean_cells(c)
            txt += f" Averaged over the last readings, the evolving pond held {mean_cells(rows):.0f} cells and the no-mutation control {mean_cells(c):.0f}."
        s.save_json("ecosystem_pond.json", {"settings": {"steps": steps, "bodies": bodies, "hunters": hunters, "cells": cells, "seed": seed}, "metrics": metrics, "series": rows})
        s.record("pond", {"bodies": bodies, "hunters": hunters}, "pond", {"steps": steps}, metrics, seed=seed, stage="evaluation")
        from kits import ecosystem as kit
        qc = kit.KIT.run_check(metrics)
        if not qc["ok"]:
            txt += " Check: " + "; ".join(qc["issues"]) + "."
        s.save_table("ecosystem_summary.md", ["Metric", "Value"],
                     [["Final cells", last["cells"]], ["Final hunters", last["hunters"]], ["Mean cells (last 10)", f"{mean_cells(rows):.1f}"], ["Mean cell age", f"{last['age']:.1f}"]]
                     + ([["Control mean cells (last 10)", f"{mean_cells(runs['control'][3]):.1f}"]] if control else []),
                     title=f"Pond ecosystem ({steps} steps, {bodies} bodies)")
        nums = [(str(last["cells"]), "final cell count"), (f"{mean_cells(rows):.0f}", "evolving mean cells")]
        if control:
            nums.append((f"{mean_cells(runs['control'][3]):.0f}", "no-mutation control"))
        s.headline(nums)
        return s.finish(txt, metrics=metrics, check=qc)

    def as_tool(self, ctx: WorkflowContext) -> Callable:
        wf = self

        def run_ecosystem_pond(steps: int = 12000, bodies: str = "traits", hunters: int = 8, cells: int = 110, control: bool = True, seed: int = 1) -> str:
            """Run an evolving pond ecosystem and report how the populations adapt.

            Args:
                steps: Simulation steps (1000-60000). The world changes at one third and two thirds.
                bodies: 'none' (brains only), 'traits' (size, speed, sight evolve) or 'morphology' (outline and organs evolve).
                hunters: Hunters that live on cells (0-40).
                cells: Starting cells (20-160).
                control: Also run a no-mutation control for comparison.
                seed: Random seed.
            """
            return json.dumps(wf.run(ctx, steps=steps, bodies=bodies, hunters=hunters, cells=cells, control=control, seed=seed), indent=2, default=str)
        return run_ecosystem_pond
