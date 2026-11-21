"""Run a provider-neutral agentic tool loop with a local offline callback."""
from pathlib import Path

from agentforge import Agent, AgenticPolicy, GridEvacuation, Simulation, ToolSpec


def distance_to_exit(arguments):
    return abs(arguments["row"] - arguments["exit_row"]) + abs(arguments["col"] - arguments["exit_col"])


def model_turn(observation, _context, _tools, history):
    """Stand in for an LLM adapter: inspect with a tool, then choose an action."""
    if not history:
        row, col = observation["position"]
        exit_row, exit_col = observation["exit"]
        return {"tool_call": {"name": "distance_to_exit", "arguments": {
            "row": row, "col": col, "exit_row": exit_row, "exit_col": exit_col,
        }}}

    distance = history[-1]["result"]
    action = "right" if observation["position"][1] < observation["exit"][1] else "left"
    return {"action": action, "rationale": f"Tool reports Manhattan distance {distance}."}


def main():
    policy = AgenticPolicy(
        callback=model_turn,
        tools=[ToolSpec(
            "distance_to_exit",
            "Measure Manhattan distance between an agent and the exit.",
            distance_to_exit,
            parameters={
                "type": "object",
                "properties": {
                    "row": {"type": "integer"},
                    "col": {"type": "integer"},
                    "exit_row": {"type": "integer"},
                    "exit_col": {"type": "integer"},
                },
                "required": ["row", "col", "exit_row", "exit_col"],
                "additionalProperties": False,
            },
            validate_arguments=lambda args: all(isinstance(args.get(key), int) for key in (
                "row", "col", "exit_row", "exit_col",
            )),
        )],
        allowed_actions=("up", "right", "down", "left", "wait"),
        max_tool_calls=2,
    )
    simulation = Simulation(
        name="Agentic tool-use evacuation",
        environment=lambda: GridEvacuation(
            width=5, height=5, starts={"resident": (2, 0)}, exit=(2, 4),
        ),
        agents=[Agent("resident", policy)],
        metadata={"model": "offline stand-in", "tools": ["distance_to_exit"]},
    )
    result = simulation.run(seed=17, max_steps=20)
    output = Path(__file__).resolve().parents[1] / "outputs" / "agentic_tool_loop.json"
    result.save(output)
    replay = result.save_grid_replay(output.with_name("agentic_tool_loop_replay.html"))
    print("Episode:", result.summary)
    print("First audited tool call:", result.decisions[0]["details"]["tool_calls"][0])
    print("Saved trace:", output)
    print("Saved replay:", replay)


if __name__ == "__main__":
    main()
