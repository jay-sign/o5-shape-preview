"""Mixed rule and LLM-policy simulation; the model callback is an offline stand-in."""
from pathlib import Path

from agentforge import Agent, GridEvacuation, LLMPolicy, RulePolicy, Simulation


def choose_toward_exit(observation, _context):
    """Small deterministic baseline used for the two rule-controlled people."""
    row, col = observation["position"]
    exit_row, exit_col = observation["exit"]
    walls = {tuple(cell) for cell in observation["walls"]}
    occupied = {tuple(person["position"]) for person in observation["other_agents"] if not person["evacuated"]}
    choices = (("up", (-1, 0)), ("right", (0, 1)), ("down", (1, 0)), ("left", (0, -1)), ("wait", (0, 0)))
    legal = []
    for action, (dr, dc) in choices:
        target = (row + dr, col + dc)
        if not (0 <= target[0] < observation["grid_size"][0] and 0 <= target[1] < observation["grid_size"][1]):
            continue
        if target in walls or target in occupied:
            continue
        distance = abs(target[0] - exit_row) + abs(target[1] - exit_col)
        legal.append((distance, action))
    return min(legal, default=(0, "wait"))[1]


def offline_llm_decision(observation, context):
    """Replace this callback with an LLM call that returns a legal action."""
    action = choose_toward_exit(observation, context)
    return {"action": action, "rationale": "Offline demo policy: move toward the exit."}


def make_environment():
    return GridEvacuation(
        width=7,
        height=5,
        starts={"resident_a": (0, 0), "resident_b": (4, 0), "resident_c": (2, 0)},
        exit=(2, 6),
    )


def main():
    simulation = Simulation(
        name="Mixed-policy evacuation",
        environment=make_environment,
        agents=[
            Agent("resident_a", RulePolicy(choose_toward_exit, name="shortest_step")),
            Agent("resident_b", RulePolicy(choose_toward_exit, name="shortest_step")),
            Agent(
                "resident_c",
                LLMPolicy(offline_llm_decision, allowed_actions=("up", "right", "down", "left", "wait"), max_calls=1000),
                decision_interval=2,
            ),
        ],
        metadata={"scenario": "shared exit", "llm_mode": "offline callback example"},
    )
    batch = simulation.run_many(seeds=[7, 11, 19], max_steps=80)
    output = Path(__file__).resolve().parents[1] / "outputs" / "mixed_agent_evacuation.json"
    batch.save(output)
    replay = batch.results[0].save_grid_replay(output.with_name("mixed_agent_evacuation_replay.html"))
    print("Summary:", batch.summary)
    print("Saved trace:", output)
    print("Saved replay:", replay)
    print("Example LLM decision:", next(item for item in batch.results[0].decisions if item["agent_id"] == "resident_c"))


if __name__ == "__main__":
    main()

