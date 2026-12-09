"""High-speed impact workflow: a vehicle into a wall with different absorbers, slow-motion Blender film."""

from __future__ import annotations

import json
from typing import Any, Callable

from ._lab import Session, PALETTE
from .base import BaseWorkflow, WorkflowContext

MODES = ("bumper", "structural_crush")
KINDS = ("none", "foam", "crumple")
STRENGTHS = (0.8, 1.0, 1.15, 1.3, 1.6, 2.0, 2.5)


class ImpactDamageWorkflow(BaseWorkflow):
    routing = "A high-speed crash or heavy roof-drop crush (car, block, projectile): compares no absorber, foam and a crumple zone in MuJoCo OR runs a 3D structural lattice drop-crush onto a car body, filmed in slow motion"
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
            film: bool = True, quality: str = "fast", width: int = 0, height: int = 0, max_frames: int = 0,
            mode: str = "bumper", drop_height: float = 8.0, block_mass: float = 2600.0, t_end: float = 0.55,
            roof_check: bool | None = None, **kw) -> dict[str, Any]:
        s = Session(ctx, self.id)
        if mode not in MODES:
            return s.refuse(f"mode must be one of {', '.join(MODES)}.", kit="impact")
        if mode == "structural_crush":
            return self._run_structural(s, ctx, mass=mass, drop_height=drop_height, block_mass=block_mass,
                                        t_end=t_end, roof_check=(quality == "cinematic" if roof_check is None else bool(roof_check)),
                                        film=film, quality=quality, width=width, height=height, max_frames=max_frames)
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

    def _run_structural(self, s: Session, ctx: WorkflowContext, *, mass: float, drop_height: float, block_mass: float,
                        t_end: float, roof_check: bool, film: bool, quality: str, width: int, height: int, max_frames: int) -> dict[str, Any]:
        from kits import impact as kit
        from kits.impact.crush import build_structure, roof_crush_test, save, simulate

        if not (200 <= mass <= 10000) or not (0.5 <= drop_height <= 40) or not (100 <= block_mass <= 20000) or not (0.05 <= t_end <= 2.0) or quality not in ("fast", "cinematic"):
            return s.refuse("car_mass 200-10000 kg; drop_height 0.5-40 m; block_mass 100-20000 kg; t_end 0.05-2.0 s; quality fast|cinematic.", kit="impact")

        s.plan({"Structural mesh": 1.0, "Lattice crush simulation": 3.0, "Blender Render": 8.0 if film else 0.01})
        s.phase("Structural mesh", f"building {mass:g} kg voxel chassis")
        voxel = 0.24 if quality == "fast" else 0.14
        settle = 0.05 if quality == "fast" else 0.30
        car = build_structure(car_mass=float(mass), project=ctx.project, voxel_size=voxel)
        roof_ratio = None
        if roof_check:
            s.phase("Structural mesh", "running FMVSS-216 quasi-static roof test")
            _, roof_ratio = roof_crush_test(car, log=lambda m: s.progress(m, 0.7))
        s.check_cancel()

        s.phase("Lattice crush simulation", f"{block_mass:g} kg block from {drop_height:g} m")
        out, meta = simulate(car, drop_height=float(drop_height), block_mass=float(block_mass), t_end=float(t_end),
                             log=lambda m: s.progress(m, 0.85), settle_s=settle)
        if roof_ratio is not None:
            meta["roof_strength_to_weight"] = float(roof_ratio)
        meta["crush_m"] = float(max(0.0, float(meta["roof_top_before_m"]) - float(meta["roof_top_min_m"])))
        sim_npz = s.exp.artifacts_dir / "crush_sim.npz"
        save(out, meta, car, str(sim_npz))
        s._note("crush_sim.npz")

        t_ms = out["t"] * 1000.0
        force_kn = out["Fc"] / 1e3
        s.figure("crush_contact_force.png",
                 lambda ax: (ax.plot(t_ms, force_kn, color=PALETTE[0] if PALETTE else "#dc2626", lw=2),
                             ax.axhline(meta["peak_contact_kn"], color="#888", ls=":", lw=1)),
                 title=f"Roof contact force ({block_mass:g} kg block from {drop_height:g} m)",
                 xlabel="milliseconds since contact", ylabel="contact force (kN)")

        en_kj = out["en"] / 1e3
        s.figure("crush_energy_ledger.png",
                 lambda ax: (ax.plot(t_ms, en_kj[:, 0], label="block KE", color=PALETTE[0] if PALETTE else "#2563eb"),
                             ax.plot(t_ms, en_kj[:, 4], label="plastic deformation", color=PALETTE[1] if PALETTE else "#d97706"),
                             ax.plot(t_ms, en_kj[:, 3], label="elastic strain", color=PALETTE[2] if PALETTE else "#10b981"),
                             ax.legend(loc="right")),
                 title="Structural impact energy partitioning",
                 xlabel="milliseconds since contact", ylabel="energy (kJ)")

        s.save_table("structural_crush_summary.md",
                     ["metric", "value", "notes"],
                     [
                         ["Impact KE", f"{meta['ke_impact_kj']:.1f} kJ", f"v = {meta['v_impact']:.1f} m/s"],
                         ["Peak contact force", f"{meta['peak_contact_kn']:.0f} kN", f"{meta['peak_block_g']:.1f} g on falling block"],
                         ["Max roof intrusion", f"{meta['crush_m']:.2f} m", f"roof top {meta['roof_top_before_m']:.2f} -> {meta['roof_top_after_m']:.2f} m"],
                         ["Plastic work dissipated", f"{meta['plastic_work_kj']:.1f} kJ", f"{100 * meta['plastic_work_kj'] / max(1e-6, meta['ke_impact_kj']):.0f}% of impact KE"],
                         ["Glass fractured", f"{100 * meta['glass_broken_fraction']:.0f}%", "brittle windscreen/roof threshold ~1% strain"],
                         ["Roof strength-to-weight", f"{roof_ratio:.2f}x" if roof_ratio is not None else "skipped (fast draft)", "FMVSS-216 style quasi-static check"],
                     ],
                     title=f"Structural drop crush ({block_mass:g} kg from {drop_height:g} m onto {mass:g} kg car)")

        qc = kit.KIT.run_check(meta)
        s.save_json("impact_summary.json", {"mode": "structural_crush", "meta": meta, "check": qc})
        s.record("structural_crush", {"drop_height": drop_height, "block_mass": block_mass, "car_mass": mass},
                 "car_chassis", {"drop_height": drop_height, "block_mass": block_mass},
                 {k: float(v) for k, v in meta.items() if isinstance(v, (int, float))}, stage="evaluation")

        video = None
        if film:
            s.check_cancel()
            s.phase("Blender Render", f"structural crush ({quality})")
            try:
                from kits.impact.crush_film import compose_film
                from kits.impact.crush_render import render_crush_frames

                frames_dir = s.exp.dir / "temp" / "crush_frames"
                w_px = width or (640 if quality == "fast" else 960)
                h_px = height or (360 if quality == "fast" else 540)
                samples = 2 if quality == "fast" else 6
                n_max = max_frames or (24 if quality == "fast" else 60)
                render_crush_frames(sim_npz, frames_dir, w=w_px, h=h_px, samples=samples, max_frames=n_max,
                                    progress=lambda f: s.progress("rendering deformed frames", f))
                out_mp4 = s.path("structural_crush.mp4")
                compose_film(sim_npz, frames_dir, out_mp4)
                video = s._note("structural_crush.mp4")
            except Exception as exc:
                s.progress(f"Blender film skipped ({type(exc).__name__}: {exc})")

        swr_label = f"{roof_ratio:.2f}x" if roof_ratio is not None else "n/a (fast)"
        s.headline([
            (f"{meta['crush_m']:.2f} m", "max roof intrusion"),
            (f"{meta['peak_contact_kn']:.0f} kN", "peak contact force"),
            (f"{100 * meta['plastic_work_kj'] / max(1e-6, meta['ke_impact_kj']):.0f}%", "KE absorbed plastically"),
            (swr_label, "roof strength-to-weight"),
        ], next_steps="Inspect crush_contact_force.png and structural_crush_summary.md; test a lower drop height or lighter block")
        return s.finish(
            f"3D structural crush ({block_mass:g} kg dropped {drop_height:g} m, {meta['ke_impact_kj']:.0f} kJ): "
            f"roof intruded {meta['crush_m']:.2f} m ({100 * meta['glass_broken_fraction']:.0f}% glass fractured), "
            f"peak contact force {meta['peak_contact_kn']:.0f} kN.",
            video=video, check=qc, meta=meta,
        )

    def as_tool(self, ctx: WorkflowContext) -> Callable:
        wf = self

        def run_impact_damage(mass: float = 1200.0, speed: float = 15.0, depth: float = 0.7, absorbers: str = "none,foam,crumple",
                              film: bool = True, quality: str = "fast", mode: str = "bumper",
                              drop_height: float = 8.0, block_mass: float = 2600.0, t_end: float = 0.55) -> str:
            """Crash a vehicle into a wall with different absorbers OR drop a heavy block onto a 3D deformable car chassis.

            Args:
                mass: Vehicle mass in kg (50-40000 for bumper; 200-10000 for structural_crush).
                speed: Wall impact speed in m/s (2-60, bumper mode).
                depth: Absorber depth in metres (0.2-1.5, bumper mode).
                absorbers: Comma list from none, foam, crumple (bumper mode).
                film: Render a slow-motion Blender film.
                quality: fast or cinematic.
                mode: bumper (1D absorber optimization) or structural_crush (3D finite-strain chassis lattice).
                drop_height: Drop height in metres (0.5-40, structural_crush mode).
                block_mass: Falling block mass in kg (100-20000, structural_crush mode).
                t_end: Simulated contact duration in seconds (0.15-2.0, structural_crush mode).
            """
            return json.dumps(wf.run(ctx, mass=mass, speed=speed, depth=depth, absorbers=absorbers, film=film,
                                     quality=quality, mode=mode, drop_height=drop_height, block_mass=block_mass,
                                     t_end=t_end), indent=2, default=str)
        return run_impact_damage
