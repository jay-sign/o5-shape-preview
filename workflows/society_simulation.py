"""Agent-based society workflow: compare two (or more) rule sets on identical populations."""

from __future__ import annotations

import json
from dataclasses import fields
from typing import Any, Callable

import numpy as np

from kernel.lab.society import Rules, run, replicate
from ._lab import Session, PALETTE
from .base import BaseWorkflow, WorkflowContext

PRESETS = {
    "low_tax_market": Rules(name="Low tax, no redistribution", tax_rate=0.05, redistribution="none"),
    "welfare_state": Rules(name="High tax, needs-based welfare", tax_rate=0.45, redistribution="needs", punishment=0.1),
    "flat_ubi": Rules(name="Moderate tax + universal basic income", tax_rate=0.3, redistribution="equal"),
    "zero_tax": Rules(name="Zero tax", tax_rate=0.0, redistribution="none"),
    "democracy": Rules(name="Majority-vote tax", tax_rate=0.2, redistribution="equal", voting="majority"),
    "strict_enforcement": Rules(name="Cooperation enforced (sanctions)", tax_rate=0.2, redistribution="equal", punishment=0.8),
}


class SocietySimulationWorkflow(BaseWorkflow):
    routing = 'Economic rules in a society (tax, wealth tax, redistribution, punishment, inheritance, voting) measured as inequality and cooperation. For agents that evolve under sharing, raiding or hoarding use `run_society_rules`'

    @property
    def id(self) -> str:
        return "society_simulation"

    @property
    def tool_name(self) -> str:
        return "run_society_simulation"

    @property
    def title(self) -> str:
        return "Society Under Different Rules"

    @property
    def description(self) -> str:
        return (
            "Agent-based simulation of a society (hundreds of agents producing, trading, paying taxes, cooperating in a "
            "public-goods game, and imitating successful neighbours) under two or more rule sets on identical populations. "
            "Reports wealth inequality (Gini), bottom-20% wealth, cooperation rate and output, replicated over seeds with "
            "spread. Rule levers: tax_rate, wealth_tax, redistribution (none/equal/needs), punishment of defectors, "
            "inheritance_tax, mobility, majority voting. A stylised toy model: shows mechanisms, not predictions about a real country."
        )

    @property
    def kind(self) -> str:
        return "fast_sim"

    def run(self, ctx: WorkflowContext, rulesets_json: str = "", preset_a: str = "low_tax_market", preset_b: str = "welfare_state",
            agents: int = 300, steps: int = 240, seeds: int = 5, **kw) -> dict[str, Any]:
        s = Session(ctx, self.id)
        valid = {f.name for f in fields(Rules)}
        try:
            if rulesets_json:
                sets = []
                for item in json.loads(rulesets_json):
                    bad = sorted(set(item) - valid)
                    if bad:
                        return s.finish(f"Unknown rule fields {bad}; valid: {sorted(valid)}.", success=False)
                    sets.append(Rules(**item))
            else:
                if preset_a not in PRESETS or preset_b not in PRESETS:
                    return s.finish(f"Unknown preset. Choose from {sorted(PRESETS)}.", success=False)
                sets = [PRESETS[preset_a], PRESETS[preset_b]]
        except (json.JSONDecodeError, TypeError) as exc:
            return s.finish(f"rulesets_json invalid: {exc}", success=False)
        if len(sets) < 2 or len(sets) > 6 or not (50 <= agents <= 2000 and 20 <= steps <= 1000 and 1 <= seeds <= 20):
            return s.finish("Need 2-6 rule sets; agents 50-2000, steps 20-1000, seeds 1-20.", success=False)
        s.phase("Society Simulation", f"{len(sets)} rule sets x {seeds} seeds, {agents} agents, {steps} steps")
        rep, traj = {}, {}
        for r in sets:
            s.check_cancel()
            rep[r.name] = replicate(r, seeds=range(seeds), n=agents, steps=steps)
            traj[r.name] = run(r, n=agents, steps=steps, seed=0)["history"]
            s.record(r.name, r.__dict__, "society", {"agents": agents, "steps": steps, "seeds": seeds},
                     {k: v[0] for k, v in rep[r.name].items()}, seed=0)
        names = [r.name for r in sets]

        def panel(metric, title, ylabel, fname):
            def draw(ax):
                for i, n in enumerate(names):
                    ax.plot(traj[n][metric], color=PALETTE[i % len(PALETTE)], lw=2.3, label=n)
            s.figure(fname, draw, title=title, xlabel="Step", ylabel=ylabel)
        panel("gini", "Inequality over time", "Gini coefficient", "society_inequality.png")
        panel("coop_rate", "Cooperation over time", "Share of cooperators", "society_cooperation.png")
        panel("bottom20", "Wealth of the poorest 20%", "Mean wealth", "society_bottom20.png")
        s.save_table("society_comparison.md", ["Rule set", "Gini", "Poorest 20% wealth", "Mean wealth", "Cooperation", "Output"],
                     [[n, *(f"{rep[n][k][0]:.2f} ± {rep[n][k][1]:.2f}" for k in ("gini", "bottom20", "mean_wealth", "coop_rate", "output"))] for n in names],
                     f"Mean ± sd over {seeds} seeds (last 20 steps)")
        s.save_json("society_results.json", {"rulesets": [r.__dict__ for r in sets], "summary": rep,
                                             "model": "stylised agent-based model"})
        a, b = names[0], names[1]
        ga, gb = rep[a]["gini"], rep[b]["gini"]
        sep = abs(ga[0] - gb[0]) > 2 * max(ga[1], gb[1], 1e-9)
        return s.finish(f"'{a}': Gini {ga[0]:.2f}, poorest-20% wealth {rep[a]['bottom20'][0]:.0f}, cooperation {100*rep[a]['coop_rate'][0]:.0f}%. "
                        f"'{b}': Gini {gb[0]:.2f}, poorest-20% {rep[b]['bottom20'][0]:.0f}, cooperation {100*rep[b]['coop_rate'][0]:.0f}%. "
                        f"Inequality difference is {'larger than' if sep else 'within'} seed noise. Toy model, not a prediction.",
                        metrics=rep)

    def as_tool(self, ctx: WorkflowContext) -> Callable:
        wf = self

        def run_society_simulation(rulesets_json: str = "", preset_a: str = "low_tax_market", preset_b: str = "welfare_state",
                                   agents: int = 300, steps: int = 240, seeds: int = 5) -> str:
            """Compare how a society evolves under different rules (agent-based, seconds to run).

            Args:
                rulesets_json: Optional JSON list of rule objects {name, tax_rate, wealth_tax, redistribution ('none'|'equal'|'needs'),
                    public_good_mult, punishment, inheritance_tax, mobility, voting ('none'|'majority')}. Overrides presets.
                preset_a: First preset: low_tax_market, welfare_state, flat_ubi, zero_tax, democracy, strict_enforcement.
                preset_b: Second preset (same choices).
                agents: Population size (50-2000).
                steps: Time steps (20-1000).
                seeds: Replications for error bars (1-20).
            """
            return json.dumps(wf.run(ctx, rulesets_json=rulesets_json, preset_a=preset_a, preset_b=preset_b, agents=agents, steps=steps, seeds=seeds), indent=2)
        return run_society_simulation
