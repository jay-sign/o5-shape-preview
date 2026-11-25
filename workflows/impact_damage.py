"""High-speed impact workflow: a vehicle into a wall with different absorbers, slow-motion Blender film."""

from __future__ import annotations

import json
from typing import Any, Callable

from ._lab import Session, PALETTE
from .base import BaseWorkflow, WorkflowContext

KINDS = ("none", "foam", "crumple")
STRENGTHS = (0.8, 1.0, 1.15, 1.3, 1.6, 2.0, 2.5)


class ImpactDamageWorkflow(BaseWorkflow):
    routing = "A high-speed crash into a wall (car, block, projectile): compares no absorber, foam and a crumple zone on peak deceleration and energy absorbed, filmed in slow motion"
    kit = "impact"   # the kit this workflow's own agent works from (playbook, references, check)

    @property
    def id(self) -> str:
        return "impact_damage"

    @property
    def tool_name(self) -> str:
        return "run_impact_damage"

    @property
    def title(self) -> str:
        return "Impact & Damage"

    @property
    def description(self) -> str:
        return (
            "Drives a vehicle of a given mass and speed into a wall in MuJoCo, with no absorber, a foam bumper or a crumple zone "
            "(constant-force crush cells). Searches each absorber's strength for the lowest peak deceleration that does not bottom out, "
            "and returns peak g, stopping distance, energy absorbed, a deceleration chart and a slow-motion Blender film of the best design."
        )

    @property
    def kind(self) -> str:
        return "visual_sim"

    def run(self, ctx: WorkflowContext, mass: float = 1200.0, speed: float = 15.0, depth: float = 0.7, absorbers: str = "none,foam,crumple",
            film: bool = True, quality: str = "fast", width: int = 0, height: int = 0, max_frames: int = 0, **kw) -> dict[str, Any]:
        s = Session(ctx, self.id)
        from kits import impact as kit
        from kits.impact.model import design, run
        kinds = [k.strip() for k in absorbers.split(",") if k.strip()]
        if not kinds or any(k not in KINDS for k in kinds) or not (50 <= mass <= 40000) or not (2 <= speed <= 60) or not (0.2 <= depth <= 1.5) or quality not in ("fast", "cinematic"):
            return s.refuse(f"absorbers from {', '.join(KINDS)}; mass 50-40000 kg; speed 2-60 m/s; depth 0.2-1.5 m; quality fast|cinematic.", kit="impact")

        results, rows = {}, []
        s.plan({"Crash tests": 1.0, "Blender Render": 6.0 if film else 0.01})
        s.phase("Crash tests", "searching absorber strengths")
        total = sum(1 if k == "none" else len(STRENGTHS) for k in kinds)
        done = 0
        for kind in kinds:
            tries = [1.0] if kind == "none" else list(STRENGTHS)
            best = None
            for i, st in enumerate(tries):
                s.progress(f"{kind}, strength {st:g}", done / total)
                done += 1
                d = design(kind, mass, speed, depth, strength=st)
                r = run(d)
                s.check_cancel()
                ok = not r["bottomed_out"] and r["residual_speed_m_s"] < 0.5 * speed
                key = (not ok, r["peak_g"])
                if best is None or key < best[0]:
                    best = (key, st, d, r)
            _, st, d, r = best
            results[kind] = {"strength": st, "design": d, "res": r}
            rows.append([kind, st, round(r["peak_g"], 1), round(r["stop_distance_m"], 2), round(r["absorbed_pct"]), round(r["absorber_used_pct"]), "yes" if r["bottomed_out"] else "no"])
        s.save_table("impact_designs.md", ["absorber", "strength", "peak g", "stop distance (m)", "energy absorbed (%)", "absorber used (%)", "bottomed out"], rows,
                     title=f"{mass:g} kg at {speed:g} m/s ({0.5 * mass * speed ** 2 / 1000:.0f} kJ)")

        def curves(ax):
            for i, (k, v) in enumerate(results.items()):
                ax.plot([t * 1000 for t in v["res"]["times"]], v["res"]["decel_g"], label=f"{k}: {v['res']['peak_g']:.0f} g", color=PALETTE[i % len(PALETTE)] if PALETTE else None)
            top = max(60, kit.LIMIT_G * 1.6)
            ax.axhline(kit.LIMIT_G, color="#b33", ls="--", lw=1); ax.legend(loc="upper right"); ax.set_xlim(0, 150); ax.set_ylim(0, top)
            for k, v in results.items():                      # a spike far above the scale is marked, not left as an unexplained vertical line
                if v["res"]["peak_g"] > top:
                    i = max(range(len(v["res"]["decel_g"])), key=lambda j: v["res"]["decel_g"][j])
                    ax.annotate(f"{v['res']['peak_g']:.0f} g (off the scale)", (v["res"]["times"][i] * 1000, top * 0.97), xytext=(8, -4), textcoords="offset points", fontsize=9, va="top")
        s.figure("impact_deceleration.png", curves, title="Deceleration of the vehicle during the crash (dashed: 40 g limit)", xlabel="milliseconds", ylabel="g")

        bk = min(results, key=lambda k: (not kit.check_impact(results[k]["res"])["ok"], results[k]["res"]["peak_g"]))
        best = results[bk]
        qc = kit.KIT.run_check(best["res"])
        s.record("impact", {"absorber": bk, "strength": best["strength"]}, "wall", {"mass": mass, "speed": speed}, {k: v for k, v in best["res"].items() if isinstance(v, (int, float))}, stage="evaluation")
        video = None
        if film:
            from shape_tools.film import film_trajectory
            s.check_cancel()          # a stop here keeps everything made so far and skips the long render
            s.phase("Blender Render", f"{bk}, slow motion, {quality} quality")
            rr = run(best["design"], record=True, capture_fps=300.0)
            traj = rr["recorder"].finish(30, camera="action")
            out = film_trajectory(s, traj, quality=quality, width=width, height=height, max_frames=max_frames, kit="impact")
            if out["ok"]:
                video = out["video"]
            else:
                s.progress("The film did not render: " + out["error"][-200:])
        s.save_json("impact_summary.json", {"best": bk, "designs": {k: {kk: vv for kk, vv in v["res"].items() if isinstance(vv, (int, float, bool, str))} for k, v in results.items()}, "check": qc})
        parts = "; ".join(f"{k}: {v['res']['peak_g']:.0f} g peak, stops in {v['res']['stop_distance_m']:.2f} m" for k, v in results.items())
        verdict = "within the 40 g limit" if qc["ok"] else "; ".join(qc["issues"])
        s.headline([(f"{results[bk]['res']['peak_g']:.0f} g", f"peak deceleration with {bk}"), (f"{results['none']['res']['peak_g']:.0f} g" if "none" in results else "-", "with no absorber"),
                    (f"{results[bk]['res']['stop_distance_m']:.2f} m", "stopping distance"), ("40 g", "survivable limit used")], next_steps="Try a different impact speed or mass; Compare a second absorber geometry")
        return s.finish(f"{mass:g} kg at {speed:g} m/s ({0.5 * mass * speed ** 2 / 1000:.0f} kJ). {parts}. Best: {bk}, {verdict}.", video=video, designs=rows, check=qc)

    def as_tool(self, ctx: WorkflowContext) -> Callable:
        wf = self

        def run_impact_damage(mass: float = 1200.0, speed: float = 15.0, depth: float = 0.7, absorbers: str = "none,foam,crumple",
                              film: bool = True, quality: str = "fast") -> str:
            """Crash a vehicle into a wall with different absorbers and film it in slow motion.

            Args:
                mass: Vehicle mass in kg (50-40000).
                speed: Impact speed in m/s (2-60).
                depth: Absorber depth in metres (0.2-1.5).
                absorbers: Comma list from none, foam, crumple.
                film: Render a slow-motion Blender film of the best design.
                quality: fast or cinematic.
            """
            return json.dumps(wf.run(ctx, mass=mass, speed=speed, depth=depth, absorbers=absorbers, film=film, quality=quality), indent=2, default=str)
        return run_impact_damage
