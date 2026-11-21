"""Simulate an emergent multi-agent social market with CognitiveAgents and memory reflection."""
import json
from pathlib import Path

from agentforge import AgentContext, CognitiveAgent, CommunicationBus, GeminiPolicy


def main():
    output = Path(__file__).resolve().parents[1] / "outputs"
    output.mkdir(parents=True, exist_ok=True)

    bus = CommunicationBus()

    # 1. Instantiate cognitive agents with distinct personas and actions
    alice = CognitiveAgent(
        "trader_alice",
        GeminiPolicy(persona="Resource merchant seeking high profit margins.", allowed_actions=["SELL", "HOLD", "BUY"]),
        communication_bus=bus,
    )
    bob = CognitiveAgent(
        "buyer_bob",
        GeminiPolicy(persona="Prudent artisan acquiring timber and metals.", allowed_actions=["BID", "PASS"]),
        communication_bus=bus,
    )

    simulation_trace = []

    print("Running cognitive multi-agent market simulation (10 ticks)...")
    for tick in range(1, 11):
        # 1. Environmental messages / inter-agent messaging
        if tick == 1:
            bus.send_direct("trader_alice", "buyer_bob", {"offer": "timber", "units": 5, "price_per_unit": 12})
        elif tick == 4:
            bus.post_public("trader_alice", "market_bulletin", "Surplus metals available at central depot.")

        # 2. Agent perception & deliberation
        obs_alice = {"market_index": 100 + tick * 2, "inventory": {"timber": 20, "gold": 50}}
        obs_bob = {"market_index": 100 + tick * 2, "inventory": {"timber": 2, "gold": 80}}

        dec_alice = alice.step(obs_alice, AgentContext("trader_alice", 42, tick))
        dec_bob = bob.step(obs_bob, AgentContext("buyer_bob", 42, tick))

        record = {
            "tick": tick,
            "alice_action": dec_alice.action,
            "bob_action": dec_bob.action,
            "alice_thought": dec_alice.details.get("thought"),
            "bob_thought": dec_bob.details.get("thought"),
        }
        simulation_trace.append(record)

    # 3. Save trace and inspect episodic memory
    trace_file = output / "cognitive_market_simulation.json"
    trace_file.write_text(json.dumps(simulation_trace, indent=2), encoding="utf-8")

    print(f"Simulation completed! Trace written to: {trace_file}")
    print(f"Alice total episodic memories: {len(alice.episodic_memory.memories)}")
    print(f"Bob total episodic memories: {len(bob.episodic_memory.memories)}")
    print("Sample Bob memory:", bob.episodic_memory.memories[0].content)


if __name__ == "__main__":
    main()
