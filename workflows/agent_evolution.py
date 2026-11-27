"""Evolving agents workflow, built on the evolab library (neural-network agents, selection rules, species)."""

from __future__ import annotations

import json
from typing import Any, Callable

import libs_path  # noqa: F401

from ._lab import Session
from .base import BaseWorkflow, WorkflowContext

SCENARIOS = (
    "predator_prey",
    "key_door",
    "left_side",
    "lava_crossing",
    "maze_runner",
    "flocking",
    "survival_economy",
    "forage_and_avoid_poison",
    "project_world",
)


def _build_project_world(project, pt, st, agents: int, seed: int = 0):
    """Build an evolab Experiment from the active project's 2D world (world.svg or world.png)."""
    if project is None:
        return None, "No active project."
    try:
        w = pt.World.from_project(project, seed=seed)
    except FileNotFoundError as exc:
        return None, str(exc)
    goal = w.material("Goal")
    a = w.species("Runner", count=agents)
    a.require(st.ends_on(goal)).prefer(-st.first_reach(goal))
    steps = max(400, (w.W + w.H) * 14)
    return pt.Experiment(w, pt.Brain(hidden=(8,), position=False, compass=[goal]), steps=steps, seed=seed), "Agents evolve neural controllers to navigate the project's 2-D world from start to goal."


def build_scenario(name: str, pt, st, agents: int, seed: int = 0, project=None):
    """Return (experiment, description) for a named evolab scenario."""
    if name == "project_world":
        return _build_project_world(project, pt, st, agents, seed=seed)
    if name in ("maze_runner", "flocking", "survival_economy", "forage_and_avoid_poison"):
        exp = getattr(pt.templates, name)(seed=seed)
        if exp.world.species_list:
            exp.world.species_list[0].count = agents
        blurbs = {
            "maze_runner": "Agents evolve neural controllers to navigate corridors and solve a 2-D maze fastest.",
            "flocking": "Agents evolve cohesive flocking behavior while staying spread cleanly across the arena.",
            "survival_economy": "Open-ended foraging economy where agents eat food to survive and reproduce.",
            "forage_and_avoid_poison": "Agents evolve to forage food while avoiding toxic poison.",
        }
        return exp, blurbs[name]
    world = pt.World(40, 26)
    wall = world.add("Wall", solid=True)
    world.border(wall)
    if name == "predator_prey":
        world.fill(wall, (12, 6, 13, 13)); world.fill(wall, (26, 12, 27, 19))
        prey = world.species("Prey", count=agents)
        pred = world.species("Predator", count=max(6, agents // 4), speed=0.85)
        world.interact(pred, prey, kill=True)
        pred.require(st.caught(prey) >= 2).prefer(st.caught(prey))
        prey.require(st.alive()).prefer(st.distance())
        return pt.Experiment(world, pt.Brain(position=False, compass=[prey, pred]), steps=300), "Predators evolve to catch prey while prey evolve to survive."
    if name == "key_door":
        key = world.add("Key", color="#E3A21A")
        door = world.add("Door", solid=True, unlocked_by=key, color="#8B5CC8")
        goal = world.add("Goal", floor=True, color="#2FA36B")
        world.fill(wall, (19, 1, 20, 24)); world.fill(door, (19, 11, 20, 14))
        for x, y in [(8, 6), (10, 20), (14, 12), (5, 14)]:
            world.put(key, x, y)
        world.fill(goal, (34, 1, 38, 24)); world.start_area((2, 2, 6, 6))
        ex = world.species("Explorer", count=agents)
        ex.require(st.touches(key) >= 1, st.ends_on(goal)).prefer(-st.first_reach(goal))
        return pt.Experiment(world, pt.Brain(position=False, compass=[key, goal]), steps=500), "Agents evolve to fetch the key, open the door and reach the goal."
    if name == "lava_crossing":
        lava = world.add("Lava", deadly=True, color="#D8452E")
        goal = world.add("Goal", floor=True, color="#2FA36B")
        world.fill(lava, (18, 1, 21, 10)); world.fill(lava, (18, 15, 21, 24)); world.fill(goal, (34, 1, 38, 24)); world.start_area((2, 2, 6, 24))
        a = world.species("Walker", count=agents)
        a.require(st.alive(), st.ends_on(goal)).prefer(-st.first_reach(goal))
        return pt.Experiment(world, pt.Brain(position=False, compass=[goal]), steps=400), "Agents evolve to find the gap in a lava field."
    safe = world.add("Left half", floor=True)                                   # left_side
    world.fill(safe, (1, 1, 19, 24))
    a = world.species("Agent", count=agents)
    a.require(st.alive(), st.ends_on(safe))
    return pt.Experiment(world, pt.Brain(hidden=(8,)), steps=300), "Only agents that end on the left half reproduce."


class AgentEvolutionWorkflow(BaseWorkflow):
    routing = (
        "Evolve neural-network agent populations in a 2-D world under selection rules "
        "(maze_runner corridor maze, predators vs prey, key and door, lava crossing, flocking, "
        "survival_economy, forage_and_avoid_poison, left_side), producing progress charts, a full-horizon "
        "multi-generation MP4 video and an interactive 2-D HTML canvas replay"
    )

    @property
    def id(self) -> str:
        return "agent_evolution"

    @property
    def tool_name(self) -> str:
        return "run_agent_evolution"

    @property
    def title(self) -> str:
        return "Agent Evolution Lab"

    @property
    def description(self) -> str:
        return (
            "Uses the evolab library: builds a 2-D world with species and a selection rule, evolves neural-network agents over "
            "generations (or open-ended survival steps), and returns a progress chart, a smooth H.264 MP4 video showing "
            "progression across generations through full goal completion, and a standalone interactive HTML canvas replay, plus a "
            "benchmark. Scenarios: predator_prey, key_door, lava_crossing, left_side, maze_runner, flocking, survival_economy, "
            "forage_and_avoid_poison."
        )

    @property
    def kind(self) -> str:
        return "simulation"

    def run(self, ctx: WorkflowContext, scenario: str = "predator_prey", generations: int = 40, agents: int = 80, seed: int = 0, **kw) -> dict[str, Any]:
        s = Session(ctx, self.id)
        if scenario not in SCENARIOS:
            return s.finish(f"scenario must be one of {', '.join(SCENARIOS)}.", success=False)
        if not (2 <= generations <= 300) or not (20 <= agents <= 400):
            return s.finish("Use generations 2-300 and agents 20-400.", success=False)
        import evolab as pt
        from evolab import stats as st
        from evolab.render import render_sim_frames

        s.phase("Building the world", scenario)
        exp, blurb = build_scenario(scenario, pt, st, agents, seed=seed, project=ctx.project)
        if exp is None:
            return s.finish(blurb, success=False)
        exp.seed = seed
        out = s.exp.artifacts_dir
        video = None
        label_title = scenario.replace("_", " ").title()
        if exp.mode == "open":
            steps = max(2000, generations * 150)
            s.phase("Simulating open-ended evolution", f"{steps} steps, {agents} founders")
            sim = exp.run_open(steps=steps, verbose=False)
            s.check_cancel()
            s.phase("Reporting", "population chart, lab report, video, replay")
            try:
                exp.plot_open(str(out / "evolution_progress.png")); s._note("evolution_progress.png")
            except Exception as exc:
                s.progress(f"evolution_progress.png skipped: {type(exc).__name__}")
            for name, fn in (
                ("evolution_replay.html", lambda p: exp.replay(p, steps=300)),
                ("evolution_lab_report.html", lambda p: exp.lab_report(p, title=f"{label_title} Lab Report")),
            ):
                try:
                    fn(str(out / name)); s._note(name)
                except Exception as exc:
                    s.progress(f"{name} skipped: {type(exc).__name__}")
            try:
                frames = render_sim_frames(exp.simulate(-1), steps=300, title=label_title, subtitle=f"Open-ended run ({steps} steps)")
                video = s.video("evolution_final.mp4", frames, fps=24) or video
            except Exception as exc:
                s.progress(f"evolution_final.mp4 skipped: {type(exc).__name__}")
            last_counts = sim.log[-1]["n"] if sim.log else {}
            bench = {"steps": int(sim.t), "births": int(sim.births), "final_population": {sp.name: int(last_counts.get(sp.id, 0)) for sp in exp.world.species_list}}
        else:
            s.phase("Evolving", f"{generations} generations of {agents} agents")
            exp.train(generations, verbose=False, callback=lambda *a, **k: s.check_cancel())
            s.phase("Reporting", "progress chart, video, replay, benchmark")
            exp.plot_progress(str(out / "evolution_progress.png")); s._note("evolution_progress.png")
            try:
                frames = exp.generations_frames(title=label_title)
                video = s.video("evolution_final.mp4", frames, fps=24) or video
            except Exception as exc:
                s.progress(f"evolution_final.mp4 skipped: {type(exc).__name__}")
            try:
                exp.replay(str(out / "evolution_replay.html")); s._note("evolution_replay.html")
            except Exception as exc:
                s.progress(f"evolution_replay.html skipped: {type(exc).__name__}")
            bench = exp.benchmark(agents=min(40, agents))
            if exp.history:
                last_recs = exp.history[-1]
                bench["final_population"] = {
                    sp.name: round(float(last_recs.species[sp.id].success), 1)
                    for sp in exp.world.species_list if sp.id in last_recs.species
                }
        s.save_json("agent_evolution.json", {"scenario": scenario, "generations": generations, "agents": agents, "benchmark": bench})
        s.record("evolution", {"scenario": scenario, "agents": agents}, scenario, {"generations": generations}, {k: v for k, v in _flat(bench).items()}, seed=seed, stage="evaluation")
        if scenario == "survival_economy":
            pop = bench.get("final_population") or {}
            pop_str = ", ".join(f"{k}: {v}" for k, v in pop.items()) or str(bench.get("births", 0))
            s.save_table("evolution_summary.md", ["Scenario", "Steps", "Births", "Final Population"], [[scenario, bench.get("steps", steps), bench.get("births", 0), pop_str]], title="Open-ended evolution")
            s.headline([(str(bench.get("steps", steps)), "steps simulated"), (str(bench.get("births", 0)), "total births")])
        else:
            champ = bench.get("champions") or {}
            untr = bench.get("untrained") or {}
            rows = [[sp, f"{float(untr.get(sp, 0)):.0f}%", f"{float(champ.get(sp, 0)):.0f}%"] for sp in (champ or untr)]
            if rows:
                s.save_table("evolution_summary.md", ["Species", "Untrained", "Champion"], rows, title=f"{label_title} ({generations} generations)")
            first_sp = next(iter(champ), "agents")
            first_ch = champ.get(first_sp)
            first_un = untr.get(first_sp)
            nums = [(f"{float(first_ch):.0f}%", f"{first_sp} champion solve rate")] if first_ch is not None else []
            if first_un is not None:
                nums.append((f"{float(first_un):.0f}%", "untrained baseline"))
            nums.append((str(generations), "generations"))
            s.headline(nums)
        return s.finish(f"{blurb} {generations} generations done. Benchmark: {json.dumps(_flat(bench), default=str)[:300]}", video=video, benchmark=bench)

    def as_tool(self, ctx: WorkflowContext) -> Callable:
        wf = self

        def run_agent_evolution(scenario: str = "predator_prey", generations: int = 40, agents: int = 80, seed: int = 0) -> str:
            """Evolve neural-network agents in a 2-D world and show how they learned.

            Args:
                scenario: predator_prey, key_door, lava_crossing, left_side, maze_runner, flocking, survival_economy, forage_and_avoid_poison or project_world.
                generations: Generations to evolve (2-300; maps to open-ended simulation steps for survival_economy).
                agents: Population per species (20-400).
                seed: Random seed.
            """
            return json.dumps(wf.run(ctx, scenario=scenario, generations=generations, agents=agents, seed=seed), indent=2, default=str)
        return run_agent_evolution


def _flat(d, prefix="") -> dict:
    out = {}
    if isinstance(d, dict):
        for k, v in d.items():
            out.update(_flat(v, f"{prefix}{k}_"))
    elif isinstance(d, (int, float)):
        out[prefix.rstrip("_")] = float(d)
    return out
