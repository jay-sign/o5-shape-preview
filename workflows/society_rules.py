"""Society-under-rules workflow, built on evolab custom actions: the same world and agents, two rule sets, several seeds."""

from __future__ import annotations

import json
from typing import Any, Callable

import numpy as np

from ._lab import Session, PALETTE
from .base import BaseWorkflow, WorkflowContext


class SocietyRulesWorkflow(BaseWorkflow):
    routing = "How a society of evolving agents turns out under two different rule sets (sharing vs raiding vs hoarding) in the same world, with a replay of each; the default for 'society under different rules'"
    kit = "society"   # the kit this workflow's own agent works from (playbook, references, check)

    @property
    def id(self) -> str:
        return "society_rules"

    @property
    def tool_name(self) -> str:
        return "run_society_rules"

    @property
    def title(self) -> str:
        return "Society Under Different Rules"

    @property
    def description(self) -> str:
        return (
            "Uses evolab's open-ended mode with custom actions: neural-network agents live and reproduce on the same food field; "
            "only the rules differ (sharing: give energy to a neighbour, raiding: take it, hoarding: neither). Each rule set runs "
            "on the same seeds. Returns population, mean wealth and Gini inequality over time, a final-state comparison with the "
            "spread across seeds, and a replay of each society."
        )

    @property
    def kind(self) -> str:
        return "simulation"

    def run(self, ctx: WorkflowContext, rules_a: str = "sharing", rules_b: str = "raiding", steps: int = 4000, seeds: int = 3,
            agents: int = 60, scarcity: float = 0.3, replay: bool = True, **kw) -> dict[str, Any]:
        s = Session(ctx, self.id)
        from kits.society.world import RULES, build, run
        from kits import society as kit
        if rules_a not in RULES or rules_b not in RULES or rules_a == rules_b or not (500 <= steps <= 30000) or not (1 <= seeds <= 8) \
                or not (20 <= agents <= 120) or not (0.1 <= scarcity <= 0.7):
            return s.refuse(f"Use two different rules from {', '.join(RULES)}; steps 500-30000, seeds 1-8, agents 20-120, scarcity 0.1-0.7.", kit="society")

        series: dict[str, list] = {}
        runs: dict[str, dict] = {}
        s.plan({"Simulating": 1.0})
        done_runs = 0
        for rule in (rules_a, rules_b):
            series[rule] = []
            for sd in range(seeds):
                s.phase("Simulating", f"{rule}, seed {sd + 1}/{seeds}")
                exp, parts = build(rule, seed=sd, agents=agents, scarcity=scarcity)
                sim, rows = run(exp, parts, steps, every=max(25, steps // 100), check=s.check_cancel)
                series[rule].append(rows)
                done_runs += 1
                s.progress(f"{rule}, seed {sd + 1}/{seeds} done", done_runs / (2 * seeds))
                if sd == 0 and replay:
                    runs[rule] = {"exp": exp}
                    try:
                        exp.replay(str(s.exp.artifacts_dir / f"society_{rule}.html"), steps=300); s._note(f"society_{rule}.html")
                    except Exception as exc:
                        s.progress(f"replay for {rule} skipped: {type(exc).__name__}")

        def last(rule, key):
            return [r[-1][key] for r in series[rule]]

        def draw(key, title, ylabel, fname):
            def f(ax):
                for i, rule in enumerate((rules_a, rules_b)):
                    arr = np.array([[x[key] for x in r] for r in series[rule]], float)
                    t = [x["t"] for x in series[rule][0]]
                    ax.plot(t, arr.mean(0), label=rule, color=PALETTE[i] if PALETTE else None)
                    ax.fill_between(t, arr.min(0), arr.max(0), alpha=0.18, color=PALETTE[i] if PALETTE else None)
                ax.legend()
            s.figure(fname, f, title=title, xlabel="step", ylabel=ylabel)
        draw("population", "Population (line: mean of seeds, band: range)", "agents", "society_population.png")
        draw("mean_energy", "Mean energy per agent", "energy", "society_wealth.png")
        draw("gini", "Inequality of energy (Gini; 0 equal, 1 unequal)", "Gini", "society_inequality.png")

        stat = lambda v: f"{np.mean(v):.2f} (range {np.min(v):.2f}-{np.max(v):.2f})"
        rows = [[rule, stat(last(rule, "population")), stat(last(rule, "mean_energy")), stat(last(rule, "gini"))] for rule in (rules_a, rules_b)]
        s.save_table("society_compare.md", ["rules", "final population", "mean energy", "Gini"], rows, title=f"{seeds} seeds, {steps} steps, scarcity {scarcity}")
        res = {"rules": {rule: {"final_population": float(np.mean(last(rule, "population"))), "final_mean_energy": float(np.mean(last(rule, "mean_energy"))),
                                "final_gini": float(np.mean(last(rule, "gini")))} for rule in (rules_a, rules_b)}}
        qc = kit.KIT.run_check(res)
        a, b = res["rules"][rules_a], res["rules"][rules_b]
        pa, pb = last(rules_a, "population"), last(rules_b, "population")
        separated = min(pa) > max(pb) or min(pb) > max(pa)
        s.record("society", {"rules": [rules_a, rules_b], "scarcity": scarcity}, "society", {"steps": steps, "seeds": seeds},
                 {f"{r}_{k}": v for r, d in res["rules"].items() for k, v in d.items()}, stage="evaluation")
        s.save_json("society_rules.json", {"settings": {"steps": steps, "seeds": seeds, "agents": agents, "scarcity": scarcity}, **res, "series": series, "check": qc})
        verdict = ("and the seed ranges do not overlap, so the difference is robust" if separated else "but the seed ranges overlap, so more seeds are needed before calling it")
        s.headline([(f"{a['final_population']:.0f}", f"agents under '{rules_a}'"), (f"{b['final_population']:.0f}", f"agents under '{rules_b}'"),
                    (f"{a['final_gini']:.2f}", f"inequality (Gini) under '{rules_a}'"), (f"{b['final_gini']:.2f}", f"inequality (Gini) under '{rules_b}'")],
                   next_steps="" if separated else "Run more seeds before calling the difference")
        return s.finish(f"After {steps} steps over {seeds} seeds, '{rules_a}' held {a['final_population']:.0f} agents (Gini {a['final_gini']:.2f}) and '{rules_b}' held "
                        f"{b['final_population']:.0f} (Gini {b['final_gini']:.2f}), {verdict}.", check=qc, comparison=res)

    def as_tool(self, ctx: WorkflowContext) -> Callable:
        wf = self

        def run_society_rules(rules_a: str = "sharing", rules_b: str = "raiding", steps: int = 4000, seeds: int = 3, agents: int = 60,
                              scarcity: float = 0.3, replay: bool = True) -> str:
            """Compare two societies of evolving agents that differ only in their rules.

            Args:
                rules_a: sharing, raiding or hoarding.
                rules_b: A different rule set from the same list.
                steps: Simulation steps (500-30000).
                seeds: Seeds per rule set (1-8).
                agents: Starting agents (20-120).
                scarcity: 0.1 plenty to 0.7 hard times.
                replay: Save an HTML replay of the first seed of each society.
            """
            return json.dumps(wf.run(ctx, rules_a=rules_a, rules_b=rules_b, steps=steps, seeds=seeds, agents=agents, scarcity=scarcity, replay=replay), indent=2, default=str)
        return run_society_rules
