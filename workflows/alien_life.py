"""Life-on-another-world workflow, built on evolab: the same creature evolves on a chosen planet and on Earth."""

from __future__ import annotations

import json
from typing import Any, Callable

import numpy as np

from ._lab import Session, PALETTE
from .base import BaseWorkflow, WorkflowContext


class AlienLifeWorkflow(BaseWorkflow):
    routing = "What life evolves into on a very different planet (Mars, Titan, a super-Earth, Venus, an ocean world or custom gravity, light, temperature, ocean and hazard), including how an existing creature would change, against an Earth control"
    kit = "alien"   # the kit this workflow's own agent works from (playbook, references, check)

    @property
    def id(self) -> str:
        return "alien_life"

    @property
    def tool_name(self) -> str:
        return "run_alien_life"

    @property
    def title(self) -> str:
        return "Life on Another World"

    @property
    def description(self) -> str:
        return (
            "Uses evolab's open-ended evolution with evolving bodies (size, speed, sight) and brains. The planet's gravity, light, temperature, "
            "oceans and hazards change the energy economy and the terrain; the same starting creature also evolves on Earth as a control. "
            "Returns trait trajectories for both worlds, body portraits, population curves and a plain-language summary of how the creature "
            "changed. Presets: mars, titan, super_earth, venus, ocean_world."
        )

    @property
    def kind(self) -> str:
        return "simulation"

    def run(self, ctx: WorkflowContext, planet: str = "super_earth", gravity: float = 0.0, light: float = 0.0, temperature: float = -999.0,
            ocean: float = -1.0, hazard: float = -1.0, size: float = 1.0, speed: float = 1.0, sight: float = 6.0, steps: int = 6000,
            seeds: int = 2, **kw) -> dict[str, Any]:
        s = Session(ctx, self.id)
        from kits.alien.world import build, planet_effects, run
        from kits import alien as kit
        PLANETS, planets_note = kit.planets(ctx.project)
        if planets_note:
            s.progress(planets_note)
        if planet != "custom" and planet not in PLANETS:
            return s.refuse(f"planet must be 'custom' or one of {', '.join(PLANETS)}.", kit="alien")
        p = dict(PLANETS.get(planet, PLANETS["earth"]))
        for k, v, unset in (("gravity", gravity, 0.0), ("light", light, 0.0), ("temperature", temperature, -999.0), ("ocean", ocean, -1.0), ("hazard", hazard, -1.0)):
            if v != unset:
                p[k] = v
        if not (0.5 <= p["gravity"] <= 40) or not (0.05 <= p["light"] <= 2) or not (-250 <= p["temperature"] <= 200) or not (0 <= p["ocean"] <= 0.9) \
                or not (0 <= p["hazard"] <= 0.5) or not (1000 <= steps <= 40000) or not (1 <= seeds <= 6) or not (0.6 <= size <= 1.8) or not (0.5 <= speed <= 1.7) or not (3 <= sight <= 10):
            return s.refuse("Check ranges: gravity 0.5-40, light 0.05-2, temperature -250..200 C, ocean 0-0.9, hazard 0-0.5, steps 1000-40000, seeds 1-6, size 0.6-1.8, speed 0.5-1.7, sight 3-10.", kit="alien")
        start = {"size": size, "speed": speed, "sight": sight}
        worlds = {"planet": p, "earth": PLANETS["earth"]}

        data: dict[str, list] = {k: [] for k in worlds}
        keep = {}
        s.plan({"Evolving": 1.0})
        done_runs = 0
        for label, params in worlds.items():
            for sd in range(seeds):
                s.phase("Evolving", f"{label if label == 'earth' else planet}, seed {sd + 1}/{seeds}")
                exp, parts = build(params, start, seed=sd)
                sim, rows = run(exp, steps, every=max(25, steps // 100), check=s.check_cancel)
                data[label].append(rows)
                done_runs += 1
                s.progress(f"{label if label == 'earth' else planet}, seed {sd + 1}/{seeds} done", done_runs / (len(worlds) * seeds))
                if sd == 0:
                    keep[label] = exp

        names = ("size", "speed", "sight")
        mean_final = {lab: {n: float(np.nanmean([r[-1][n] for r in data[lab]])) for n in names} | {"final_population": float(np.mean([r[-1]["population"] for r in data[lab]]))} for lab in worlds}

        for n in names:
            def draw(ax, n=n):
                for i, lab in enumerate(worlds):
                    arr = np.array([[x[n] for x in r] for r in data[lab]], float)
                    t = [x["t"] for x in data[lab][0]]
                    ax.plot(t, np.nanmean(arr, 0), label=(planet if lab == "planet" else "earth"), color=PALETTE[i] if PALETTE else None)
                ax.legend()
            s.figure(f"alien_{n}.png", draw, title=f"Evolved {n}", xlabel="step", ylabel=n)
        s.figure("alien_population.png", lambda ax: [ax.plot([x["t"] for x in data[lab][0]], np.mean([[x["population"] for x in r] for r in data[lab]], 0), label=(planet if lab == "planet" else "earth")) for lab in worlds] and ax.legend(),
                 title="Population", xlabel="step", ylabel="individuals")
        for lab, exp in keep.items():
            try:
                exp.portrait(str(s.exp.artifacts_dir / f"alien_bodies_{'earth' if lab == 'earth' else planet}.png")); s._note(f"alien_bodies_{'earth' if lab == 'earth' else planet}.png")
                exp.replay(str(s.exp.artifacts_dir / f"alien_{'earth' if lab == 'earth' else planet}.html"), steps=300); s._note(f"alien_{'earth' if lab == 'earth' else planet}.html")
            except Exception as exc:
                s.progress(f"portrait/replay for {lab} skipped: {type(exc).__name__}")

        qc = kit.KIT.run_check({"planet": mean_final["planet"], "earth": mean_final["earth"]})
        rows = [[n, start[n], round(mean_final["earth"][n], 2), round(mean_final["planet"][n], 2)] for n in names] + [["final population", "-", round(mean_final["earth"]["final_population"]), round(mean_final["planet"]["final_population"])]]
        s.save_table("alien_traits.md", ["trait", "start", "on Earth", f"on {planet}"], rows, title=f"{seeds} seeds, {steps} steps; effects {json.dumps({k: round(v, 2) for k, v in planet_effects(p).items()})}")
        shifts = {n: mean_final["planet"][n] - mean_final["earth"][n] for n in names}
        words = []
        for n, up, down in (("size", "bigger", "smaller"), ("speed", "faster", "slower"), ("sight", "longer-sighted", "shorter-sighted")):
            if abs(shifts[n]) > 0.04 * (1 if n != "sight" else 6):
                words.append(f"{down if shifts[n] < 0 else up} ({shifts[n]:+.2f} {n} against Earth)")
        metrics = {f"planet_{n}": mean_final["planet"][n] for n in names} | {f"earth_{n}": mean_final["earth"][n] for n in names} | {"planet_population": mean_final["planet"]["final_population"], "earth_population": mean_final["earth"]["final_population"]}
        s.record("alien", {"planet": planet, **p}, planet, {"steps": steps, "seeds": seeds}, metrics, stage="evaluation")
        s.save_json("alien_life.json", {"planet": p, "effects": planet_effects(p), "start": start, "final": mean_final, "series": data, "check": qc})
        txt = (f"On {planet} (gravity {p['gravity']:g} m/s2, light {p['light']:g}, {p['temperature']:g} C) the creature evolved to be " + (", ".join(words) if words else "much like its Earth cousin")
               + f". Populations ended at {mean_final['planet']['final_population']:.0f} against {mean_final['earth']['final_population']:.0f} on Earth ({seeds} seeds).")
        s.headline([(f"{mean_final['planet']['final_population']:.0f}", f"creatures on {planet}"), (f"{mean_final['earth']['final_population']:.0f}", "creatures on Earth"),
                    (f"{p['gravity']:g} m/s2", "gravity"), (f"{p['temperature']:g} C", "temperature")])
        return s.finish(txt, check=qc, final=mean_final)

    def as_tool(self, ctx: WorkflowContext) -> Callable:
        wf = self

        def run_alien_life(planet: str = "super_earth", gravity: float = 0.0, light: float = 0.0, temperature: float = -999.0, ocean: float = -1.0,
                           hazard: float = -1.0, size: float = 1.0, speed: float = 1.0, sight: float = 6.0, steps: int = 6000, seeds: int = 2) -> str:
            """Evolve a creature on another planet and compare it with Earth.

            Args:
                planet: custom, earth, mars, titan, super_earth, venus or ocean_world.
                gravity: Override gravity in m/s2 (0 = preset).
                light: Override light, 1 = Earth (0 = preset).
                temperature: Override temperature in C (-999 = preset).
                ocean: Override ocean share 0-0.9 (-1 = preset).
                hazard: Override hazard share 0-0.5 (-1 = preset).
                size: Starting creature size (0.6-1.8).
                speed: Starting creature speed (0.5-1.7).
                sight: Starting creature sight in cells (3-10).
                steps: Simulation steps (1000-40000).
                seeds: Seeds per world (1-6).
            """
            return json.dumps(wf.run(ctx, planet=planet, gravity=gravity, light=light, temperature=temperature, ocean=ocean, hazard=hazard, size=size, speed=speed, sight=sight, steps=steps, seeds=seeds), indent=2, default=str)
        return run_alien_life
