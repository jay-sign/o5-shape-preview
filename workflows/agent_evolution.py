"""Evolving agents workflow, built on the evolab library (neural-network agents, selection rules, species)."""

from __future__ import annotations

import json
from typing import Any, Callable

import libs_path  # noqa: F401

from ._lab import Session
from .base import BaseWorkflow, WorkflowContext

SCENARIOS = ("predator_prey", "key_door", "left_side", "lava_crossing")


def build_scenario(name: str, pt, st, agents: int):
    """Return (experiment, description) for a named evolab scenario."""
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
    routing = "Evolve neural-network agents in a 2-D world under a selection rule (predators vs prey, key and door maze, lava crossing, stay on one side), with progress charts, an animated replay and a benchmark"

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
            "generations, and returns a progress chart, an animated GIF and a standalone HTML replay of the final generation, plus a "
            "benchmark. Scenarios: predator_prey, key_door, lava_crossing, left_side."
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

        s.phase("Building the world", scenario)
        exp, blurb = build_scenario(scenario, pt, st, agents)
        exp.seed = seed
        s.phase("Evolving", f"{generations} generations of {agents} agents")
        exp.train(generations, verbose=False, callback=lambda *a, **k: s.check_cancel())
        out = s.exp.artifacts_dir
        s.phase("Reporting", "progress chart, replay, benchmark")
        exp.plot_progress(str(out / "evolution_progress.png")); s._note("evolution_progress.png")
        video = None
        for name, fn in (("evolution_final.gif", lambda p: exp.gif(p, steps=200)), ("evolution_replay.html", lambda p: exp.replay(p, steps=300))):
            try:
                fn(str(out / name)); s._note(name)
                video = video or (name if name.endswith(".gif") else None)
            except Exception as exc:
                s.progress(f"{name} skipped: {type(exc).__name__}")
        bench = exp.benchmark(agents=min(40, agents))
        s.save_json("agent_evolution.json", {"scenario": scenario, "generations": generations, "agents": agents, "benchmark": bench})
        s.record("evolution", {"scenario": scenario, "agents": agents}, scenario, {"generations": generations}, {k: v for k, v in _flat(bench).items()}, seed=seed, stage="evaluation")
        return s.finish(f"{blurb} {generations} generations done. Benchmark: {json.dumps(_flat(bench), default=str)[:300]}", video=video, benchmark=bench)

    def as_tool(self, ctx: WorkflowContext) -> Callable:
        wf = self

        def run_agent_evolution(scenario: str = "predator_prey", generations: int = 40, agents: int = 80, seed: int = 0) -> str:
            """Evolve neural-network agents in a 2-D world and show how they learned.

            Args:
                scenario: predator_prey, key_door, lava_crossing or left_side.
                generations: Generations to evolve (2-300).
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
