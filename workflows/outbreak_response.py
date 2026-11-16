"""Disease outbreak workflow: compare responses (SEIR + contact-network cross-check) or fit an outbreak curve."""

from __future__ import annotations

import json
from typing import Any, Callable

import numpy as np

from kernel.lab.epidemic import SEIRParams, seir, intervention_beta, fit_curve, NetworkOutbreak
from ._lab import Session, PALETTE
from .base import BaseWorkflow, WorkflowContext

DEFAULT_SCENARIOS = [
    {"name": "No response", "kind": "none"},
    {"name": "Masks (35%)", "kind": "mask", "start_day": 20, "strength": 0.35, "duration": 120},
    {"name": "Lockdown (60%, 40d)", "kind": "lockdown", "start_day": 25, "strength": 0.6, "duration": 40},
    {"name": "Vaccination (50%)", "kind": "vaccination", "vaccinated_frac": 0.5},
    {"name": "Masks + vaccination", "kind": "combo", "start_day": 20, "strength": 0.35, "duration": 120, "vaccinated_frac": 0.5},
]


class OutbreakResponseWorkflow(BaseWorkflow):
    routing = 'Disease outbreak, interventions, "which R0 explains this curve"'   # one line telling the main agent when to pick this workflow

    @property
    def id(self) -> str:
        return "outbreak_response"

    @property
    def tool_name(self) -> str:
        return "run_outbreak_simulation"

    @property
    def title(self) -> str:
        return "Outbreak Response & Curve Fitting"

    @property
    def description(self) -> str:
        return (
            "Simulate a disease outbreak in a population (SEIR model, cross-checked by a stochastic contact-network "
            "agent model). mode='compare' ranks interventions (masks, lockdown, vaccination, isolation) by deaths, "
            "peak load and attack rate. mode='fit' is the inverse problem: finds the transmission rate/R0 that "
            "reproduces an observed outbreak curve, with a confidence interval. Proxy model: well-mixed compartments, "
            "no geography, no age structure."
        )

    @property
    def kind(self) -> str:
        return "fast_sim"

    def run(self, ctx: WorkflowContext, mode: str = "compare", population: int = 100_000, r0: float = 2.5,
            latent_days: float = 3.0, infectious_days: float = 5.0, days: int = 180, ifr: float = 0.005,
            scenarios_json: str = "", observed_json: str = "", network_agents: int = 1500, **kw) -> dict[str, Any]:
        s = Session(ctx, self.id)
        gamma = 1 / infectious_days
        base = SEIRParams(beta=r0 * gamma, sigma=1 / latent_days, gamma=gamma, n=float(population), i0=max(10.0, population * 1e-4), ifr=ifr)
        mode = (mode or "compare").lower()

        if mode == "fit":
            return self._fit(s, base, observed_json, days)

        s.phase("Outbreak Scenarios", f"Simulating {population:,} people, R0={r0}, {days} days")
        try:
            scenarios = json.loads(scenarios_json) if scenarios_json else DEFAULT_SCENARIOS
        except json.JSONDecodeError as exc:
            return s.finish(f"scenarios_json is not valid JSON: {exc}", success=False)
        results = []
        for sc in scenarios:
            s.check_cancel()
            beta_fn, vax = None, float(sc.get("vaccinated_frac", 0.0))
            kind = sc.get("kind", "none")
            if kind in ("mask", "lockdown", "isolation", "combo") and sc.get("strength"):
                beta_fn = intervention_beta(base, kind, float(sc.get("start_day", 0)), float(sc["strength"]), sc.get("duration"))
            out = seir(base, days=days, beta_of_t=beta_fn, vaccinated_frac=vax)
            row = {"name": sc.get("name", kind), "spec": sc, **{k: out[k] for k in ("peak_infectious", "peak_day", "attack_rate", "deaths")}, "curve": out["I"], "t": out["t"]}
            results.append(row)
            s.record(row["name"], sc, "seir", {"population": population, "r0": r0, "days": days},
                     {"peak_infectious": row["peak_infectious"], "peak_day": row["peak_day"], "attack_rate": row["attack_rate"], "deaths": row["deaths"]})

        # stochastic network cross-check (ranking should agree with SEIR)
        net_rank = []
        if network_agents and network_agents >= 200:
            s.phase("Network Cross-check", f"Agent-based contact network with {network_agents} agents")
            for r in results:
                sp, kind = r["spec"], r["spec"].get("kind", "none")
                st = float(sp.get("strength", 0))
                no = NetworkOutbreak(n=network_agents, seed=7, beta=0.05 + 0.01 * (r0 - 2.5),
                                     mask_effect=st if kind == "mask" else (st * 0.5 if kind == "combo" else 0.0),
                                     contact_reduction=st if kind == "lockdown" else 0.0,
                                     vax_frac=float(sp.get("vaccinated_frac", 0)),
                                     isolate_prob=st if kind == "isolation" else 0.0,
                                     window=(float(sp.get("start_day", 0)), float(sp.get("start_day", 0)) + float(sp.get("duration") or 1e9))
                                     if kind in ("mask", "lockdown", "combo") else None).build()
                net = no.run(days=min(days, 150))
                r["network_attack_rate"] = net["attack_rate"]
            net_rank = [r["name"] for r in sorted(results, key=lambda r: r["network_attack_rate"])]
        seir_rank = [r["name"] for r in sorted(results, key=lambda r: r["deaths"])]
        agree = None
        if net_rank:
            pos = {n: i for i, n in enumerate(net_rank)}
            a = np.array([pos[n] for n in seir_rank], float)
            agree = float(np.corrcoef(a, np.arange(len(a)))[0, 1]) if len(a) > 2 else None

        def draw(ax):
            for i, r in enumerate(results):
                ax.plot(r["t"], r["curve"], color=PALETTE[i % len(PALETTE)], lw=2.2, label=r["name"])
        s.figure("outbreak_curves.png", draw, title="Infectious people over time", xlabel="Day", ylabel="Infectious")
        s.save_table("scenario_comparison.md", ["Scenario", "Peak infectious", "Peak day", "Attack rate", "Deaths", "Network attack rate"],
                     [[r["name"], r["peak_infectious"], r["peak_day"], f"{100*r['attack_rate']:.1f}%", r["deaths"],
                       f"{100*r['network_attack_rate']:.1f}%" if "network_attack_rate" in r else "n/a"]
                      for r in sorted(results, key=lambda r: r["deaths"])], "Interventions ranked by deaths (fewest first)")
        best = min(results, key=lambda r: r["deaths"])
        worst = max(results, key=lambda r: r["deaths"])
        s.save_json("outbreak_results.json", {"model": "SEIR + contact-network cross-check", "r0": r0, "population": population,
                                              "ranking_seir": seir_rank, "ranking_network": net_rank, "ranking_agreement": agree,
                                              "scenarios": [{k: v for k, v in r.items() if k not in ("curve", "t")} for r in results]})
        return s.finish(
            f"Best response: '{best['name']}' ({best['deaths']:.0f} deaths, attack rate {100*best['attack_rate']:.1f}%) vs "
            f"'{worst['name']}' ({worst['deaths']:.0f} deaths). Proxy SEIR model; network cross-check ranking agreement: "
            f"{'n/a' if agree is None else f'{agree:.2f}'}.",
            best=best["name"], ranking=seir_rank, ranking_agreement=agree)

    def _fit(self, s: Session, base: SEIRParams, observed_json: str, days: int) -> dict[str, Any]:
        s.phase("Curve Fitting", "Fitting transmission parameters to the observed curve")
        try:
            obs = np.array(json.loads(observed_json), float)
        except (json.JSONDecodeError, ValueError, TypeError):
            return s.finish("mode='fit' needs observed_json: a JSON list of daily infectious counts.", success=False)
        if obs.ndim != 1 or len(obs) < 8 or not np.all(np.isfinite(obs)):
            return s.finish("observed_json must be a flat list of at least 8 finite numbers.", success=False)
        fit = fit_curve(obs, base, len(obs), ("beta", "i0"))
        s.record("fit", fit["params"], "observed", {"days": len(obs)}, {"r0": fit["r0"], "r2": fit["r2"]}, stage="fit")

        def draw(ax):
            ax.plot(obs, "o", color=PALETTE[1], ms=4, label="observed")
            ax.plot(fit["pred"], color=PALETTE[0], lw=2.4, label=f"fit (R0={fit['r0']:.2f})")
        s.figure("outbreak_fit.png", draw, title="Outbreak curve fit", xlabel="Day", ylabel="Infectious")
        s.save_json("outbreak_fit.json", {"params": fit["params"], "r0": fit["r0"], "r2": fit["r2"], "ci95": fit["ci95"]})
        return s.finish(f"Fitted R0={fit['r0']:.2f} (beta={fit['params']['beta']:.3f}/day), R^2={fit['r2']:.3f}. "
                        "Parameters may trade off against each other (beta vs initial cases); see ci95.",
                        r0=fit["r0"], r2=fit["r2"], ci95=fit["ci95"])

    def as_tool(self, ctx: WorkflowContext) -> Callable:
        wf = self

        def run_outbreak_simulation(mode: str = "compare", population: int = 100000, r0: float = 2.5,
                                    latent_days: float = 3.0, infectious_days: float = 5.0, days: int = 180,
                                    ifr: float = 0.005, scenarios_json: str = "", observed_json: str = "",
                                    network_agents: int = 1500) -> str:
            """Compare outbreak responses or fit an outbreak curve (SEIR proxy model, seconds to run).

            Args:
                mode: 'compare' (rank interventions) or 'fit' (infer R0 from an observed curve).
                population: Number of people.
                r0: Basic reproduction number before any intervention.
                latent_days: Mean latent period in days.
                infectious_days: Mean infectious period in days.
                days: Simulation horizon in days.
                ifr: Infection fatality ratio (0-1).
                scenarios_json: Optional JSON list of {name, kind: none|mask|lockdown|isolation|vaccination|combo,
                    start_day, strength (0-1 transmission reduction), duration, vaccinated_frac}. Defaults to a standard set.
                observed_json: For mode='fit', JSON list of daily infectious counts.
                network_agents: Agents for the contact-network cross-check (0 disables).
            """
            return json.dumps(wf.run(ctx, mode=mode, population=population, r0=r0, latent_days=latent_days,
                                     infectious_days=infectious_days, days=days, ifr=ifr, scenarios_json=scenarios_json,
                                     observed_json=observed_json, network_agents=network_agents), indent=2)
        return run_outbreak_simulation
