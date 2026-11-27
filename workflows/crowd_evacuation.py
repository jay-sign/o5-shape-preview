"""Crowd evacuation workflow, built on agentforge's multi-agent simulation (rule and learned policies on a shared grid)."""

from __future__ import annotations

import json
from typing import Any, Callable

import libs_path  # noqa: F401

from ._lab import Session, PALETTE
from .base import BaseWorkflow, WorkflowContext

LAYOUTS = ("none", "pillars", "partition", "corridor")


class CrowdEvacuationWorkflow(BaseWorkflow):
    routing = "People leaving a room, building or venue through an exit: compare movement strategies (greedy vs shortest-path) on layouts with pillars, a partition or a corridor, with clearance times and replays"
    kit = "crowd"   # the kit this workflow's own agent works from (playbook, references, check)

    @property
    def id(self) -> str:
        return "crowd_evacuation"

    @property
    def tool_name(self) -> str:
        return "run_crowd_evacuation"

    @property
    def title(self) -> str:
        return "Crowd Evacuation"

    @property
    def description(self) -> str:
        return (
            "Uses the agentforge multi-agent simulator: a group of people on a shared grid with simultaneous moves and conflict "
            "resolution head for one exit. Compares movement strategies (greedy toward the exit, shortest path around walls) "
            "on a chosen layout (none, pillars, partition with one gap, corridor) over several seeds, and returns clearance "
            "times, completion rates, a comparison chart and an animated replay for each strategy."
        )

    @property
    def kind(self) -> str:
        return "simulation"

    def run(self, ctx: WorkflowContext, layout: str = "partition", people: int = 12, width: int = 14, height: int = 8,
            strategies: str = "greedy,shortest_path", seeds: int = 5, max_steps: int = 200, **kw) -> dict[str, Any]:
        s = Session(ctx, self.id)
        from kits.crowd.policies import POLICIES, layout as make_layout
        names = [n.strip() for n in strategies.split(",") if n.strip()]
        if layout not in LAYOUTS or any(n not in POLICIES for n in names) or not names:
            return s.finish(f"layout must be one of {', '.join(LAYOUTS)}; strategies from {', '.join(POLICIES)}.", success=False)
        if not (4 <= width <= 40) or not (4 <= height <= 30) or not (1 <= people <= 80) or not (1 <= seeds <= 30):
            return s.finish("Use width 4-40, height 4-30, people 1-80, seeds 1-30.", success=False)
        from agentforge import Agent, GridEvacuation, RulePolicy, Simulation

        exit_cell = (height // 2, width - 1)
        walls = {w for w in make_layout(layout, width, height) if w != exit_cell}
        free = [(r, c) for c in range(0, max(2, width // 3)) for r in range(height) if (r, c) not in walls]
        if len(free) < people:
            return s.finish(f"The start zone fits only {len(free)} people; reduce people or widen the room.", success=False)
        starts = {f"p{i}": p for i, p in enumerate(free[:people])}

        results = {}
        for name in names:
            s.phase("Simulating", f"{name}: {seeds} seeds")
            sim = Simulation(name=f"{layout}-{name}", environment=lambda: GridEvacuation(width=width, height=height, starts=starts, exit=exit_cell, walls=walls),
                             agents=[Agent(k, RulePolicy(POLICIES[name], name=name)) for k in starts])
            batch = sim.run_many(seeds=list(range(seeds)), max_steps=max_steps)
            results[name] = batch
            s.check_cancel()
            try:
                batch.results[0].save_grid_replay(str(s.exp.artifacts_dir / f"evacuation_{name}.html")); s._note(f"evacuation_{name}.html")
            except Exception as exc:
                s.progress(f"replay for {name} skipped: {type(exc).__name__}")

        rows = [[n, b.summary["completion_rate"], round(b.summary["mean_ticks"], 1)] for n, b in results.items()]
        s.save_table("evacuation_results.md", ["strategy", "completion rate", "mean ticks"], rows, title=f"{people} people, {layout} layout, {seeds} seeds")
        s.figure("evacuation_clearance.png", lambda ax: ax.bar([r[0] for r in rows], [r[2] for r in rows], color=PALETTE[:len(rows)] if PALETTE else None),
                 title="Mean ticks to clear the room (lower is better; capped at max steps if people stay stuck)", ylabel="ticks")
        metrics = {f"{n}_completion": b.summary["completion_rate"] for n, b in results.items()} | {f"{n}_ticks": b.summary["mean_ticks"] for n, b in results.items()}
        s.record("crowd", {"layout": layout, "people": people}, layout, {"seeds": seeds}, metrics, stage="evaluation")
        from kits import crowd as kit
        qc = kit.KIT.run_check(metrics)
        best = min(rows, key=lambda r: (-r[1], r[2]))
        text = "; ".join(f"{r[0]}: {r[1]:.0%} cleared in {r[2]:.0f} ticks" for r in rows)
        s.headline([(f"{best[1]:.0%}", f"{best[0]} clearance rate"), (f"{best[2]:.0f}", f"{best[0]} mean ticks"), (str(people), f"people ({layout})")])
        return s.finish(f"{people} people, {layout} layout, {seeds} seeds. {text}. Best: {best[0]}." + ("" if qc["ok"] else " Check: " + "; ".join(qc["issues"]) + "."), metrics=metrics, check=qc)

    def as_tool(self, ctx: WorkflowContext) -> Callable:
        wf = self

        def run_crowd_evacuation(layout: str = "partition", people: int = 12, width: int = 14, height: int = 8,
                                 strategies: str = "greedy,shortest_path", seeds: int = 5, max_steps: int = 200) -> str:
            """Simulate people leaving a room and compare movement strategies.

            Args:
                layout: none, pillars, partition (one gap) or corridor.
                people: Number of people (1-80).
                width: Room width in cells (4-40).
                height: Room height in cells (4-30).
                strategies: Comma list from greedy, shortest_path.
                seeds: Seeds per strategy (1-30).
                max_steps: Longest run in ticks.
            """
            return json.dumps(wf.run(ctx, layout=layout, people=people, width=width, height=height, strategies=strategies, seeds=seeds, max_steps=max_steps), indent=2, default=str)
        return run_crowd_evacuation
