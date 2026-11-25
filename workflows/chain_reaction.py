"""Chain-reaction kit workflow: dominoes from a start to a bell, MuJoCo physics, Blender film."""

from __future__ import annotations

import json
from typing import Any, Callable

from ._lab import Session, PALETTE
from .base import BaseWorkflow, WorkflowContext

RATIOS = (0.5, 0.6, 0.7, 0.8, 0.9, 1.0, 1.15)


class ChainReactionWorkflow(BaseWorkflow):
    routing = 'A domino chain that must reach a bell (straight, curved, up a ramp or a staircase): the default for any domino or chain-reaction request, with a spacing search, timings and a Blender film'
    kit = "chain_reaction"   # the kit this workflow's own agent works from (playbook, references, check)

    @property
    def id(self) -> str:
        return "chain_reaction"

    @property
    def tool_name(self) -> str:
        return "run_chain_reaction"

    @property
    def title(self) -> str:
        return "Chain Reaction"

    @property
    def description(self) -> str:
        return (
            "Builds a domino chain on a path (straight, curve, ramp, stairs) ending at a hinged bell, launches it with a rolling ball, "
            "and simulates it with MuJoCo. With search=True it tries a range of spacings (and a little placement noise) and keeps the most "
            "reliable one. Returns whether the bell rang, topple timings, propagation speed, a chart and a Blender film of the winning chain."
        )

    @property
    def kind(self) -> str:
        return "visual_sim"

    def run(self, ctx: WorkflowContext, path: str = "curve", dominoes: int = 28, height: float = 0.05, spacing_ratio: float = 0.7,
            search: bool = True, jitter: float = 0.04, trials: int = 3, film: bool = True, quality: str = "fast", width: int = 0,
            height_px: int = 0, max_frames: int = 0, seed: int = 0, **kw) -> dict[str, Any]:
        s = Session(ctx, self.id)
        from kits.chain_reaction.build import PATHS, build_chain, simulate
        from kits import chain_reaction as kit
        if path not in PATHS or not (6 <= dominoes <= 120) or not (0.02 <= height <= 0.12) or not (0.3 <= spacing_ratio <= 1.6) or quality not in ("fast", "cinematic") \
                or not (0 <= jitter <= 0.5) or not (1 <= trials <= 20):
            return s.refuse(f"Use path {', '.join(PATHS)}, dominoes 6-120, height 0.02-0.12 m, spacing_ratio 0.3-1.6, jitter 0-0.5, trials 1-20, quality fast|cinematic.", kit="chain_reaction")

        ratios = list(RATIOS) if search else [spacing_ratio]
        rows = []
        per = max(1, trials) if search else 1
        total_runs = len(ratios) * per
        s.plan({"Testing spacings": max(0.5, total_runs * 0.2), "Final run": 0.5, "Blender Render": (35.0 if quality == "fast" else 300.0) if film else 0.01})
        for i, r in enumerate(ratios):
            s.phase("Testing spacings", f"ratio {r:g} ({i + 1}/{len(ratios)})")
            ok, times = 0, []
            for tr in range(max(1, trials) if search else 1):
                m, info = build_chain(path, n=dominoes, height=height, spacing_ratio=r, jitter=jitter if search else 0.0, seed=seed + tr)
                res = simulate(m, info, cancel=lambda: False)
                ok += int(res["completes"]); times.append(res["bell_ring_s"])
                s.progress(f"spacing {r:g}, trial {tr + 1}/{per}", (i * per + tr + 1) / total_runs)
                s.check_cancel()
            ring = [t for t in times if t is not None]
            rows.append({"ratio": r, "success": ok / max(1, len(times)), "bell_s": min(ring) if ring else None})
        good = [r for r in rows if r["success"] == max(x["success"] for x in rows)]
        best = max(good, key=lambda r: (r["success"], r["ratio"]))      # most reliable; among equals the widest spacing (fewest dominoes' worth of path)
        s.save_table("chain_search.md", ["spacing ratio", "success rate", "time to bell (s)"], [[r["ratio"], r["success"], r["bell_s"] if r["bell_s"] is not None else "-"] for r in rows],
                     title=f"{path} chain, {dominoes} dominoes")
        if search:
            s.figure("chain_spacing.png", lambda ax: ax.bar([str(r["ratio"]) for r in rows], [r["success"] for r in rows], color=PALETTE[0] if PALETTE else None),
                     title="Bell rang: share of trials by spacing", xlabel="spacing / domino height", ylabel="success rate")

        s.phase("Final run", f"ratio {best['ratio']:g}")
        m, info = build_chain(path, n=dominoes, height=height, spacing_ratio=best["ratio"], seed=seed)
        res = simulate(m, info, record=True)
        qc = kit.KIT.run_check(res)
        t = [x for x in res["topple_times"] if x is not None]
        s.figure("chain_topple_times.png", lambda ax: ax.plot(range(len(t)), t, color=PALETTE[0] if PALETTE else None), title="Time each domino fell", xlabel="domino", ylabel="seconds")
        summary = {"path": path, "dominoes": dominoes, "spacing_ratio": best["ratio"], "completes": res["completes"], "fallen": res["fallen"],
                   "bell_ring_s": res["bell_ring_s"], "front_speed_m_s": res.get("front_speed_m_s"), "check": qc}
        s.record("chain", {"path": path, "spacing_ratio": best["ratio"]}, path, {"dominoes": dominoes}, {k: v for k, v in summary.items() if isinstance(v, (int, float))}, seed=seed, stage="evaluation")

        video = None
        if film and res.get("recorder") is not None:
            from shape_tools.film import film_trajectory
            s.check_cancel()          # a stop here keeps everything made so far and skips the long render
            s.phase("Blender Render", f"{quality} quality")
            traj = res["recorder"].finish(30, camera="action")
            out = film_trajectory(s, traj, quality=quality, width=width, height=height_px, max_frames=max_frames, kit="chain_reaction")
            if out["ok"]:
                video = out["video"]
            else:
                s.progress("The film did not render: " + out["error"][-200:])
        s.save_json("chain_reaction.json", {**summary, "search": rows})
        said = (f"The {path} chain of {dominoes} dominoes at spacing {best['ratio']:g} rang the bell at {res['bell_ring_s']:.2f} s" if res["completes"]
                else f"The {path} chain of {dominoes} dominoes stalled after {res['fallen']} dominoes at every spacing tried" if search
                else f"The {path} chain stalled after {res['fallen']} of {dominoes} dominoes at spacing {best['ratio']:g}")
        s.headline([(f"{res['fallen']} of {dominoes}", "dominoes fell"), (f"{res['front_speed_m_s']:.2f} m/s" if res.get("front_speed_m_s") else "-", "speed of the falling front"),
                    (f"{best['ratio']:g}", "spacing (fraction of domino height)")] + ([(f"{res['bell_ring_s']:.2f} s", "until the bell rang")] if res["completes"] else []))
        return s.finish(said + (f", front speed {res['front_speed_m_s']:.2f} m/s." if res.get("front_speed_m_s") else "."), video=video, chain=summary)

    def as_tool(self, ctx: WorkflowContext) -> Callable:
        wf = self

        def run_chain_reaction(path: str = "curve", dominoes: int = 28, height: float = 0.05, spacing_ratio: float = 0.7, search: bool = True,
                               jitter: float = 0.04, trials: int = 3, film: bool = True, quality: str = "fast", seed: int = 0) -> str:
            """Build and run a domino chain that should ring a bell, and film it.

            Args:
                path: straight, curve, ramp or stairs.
                dominoes: Number of dominoes (6-120).
                height: Domino height in metres (0.02-0.12).
                spacing_ratio: Centre spacing divided by height (used when search is false).
                search: Try a range of spacings and keep the most reliable.
                jitter: Placement noise during the search, as a share of spacing.
                trials: Noisy trials per spacing in the search.
                film: Render a Blender film of the final run.
                quality: fast or cinematic.
                seed: Random seed.
            """
            return json.dumps(wf.run(ctx, path=path, dominoes=dominoes, height=height, spacing_ratio=spacing_ratio, search=search, jitter=jitter,
                                     trials=trials, film=film, quality=quality, seed=seed), indent=2, default=str)
        return run_chain_reaction
