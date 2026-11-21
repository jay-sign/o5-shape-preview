"""Comprehensive unit and integration test suite for agentforge."""
import math
from pathlib import Path
import unittest
import numpy as np
import torch

from agentforge import (
    ActorCritic,
    AutoMuJoCoEnv,
    CMAES,
    CognitiveAgent,
    CommunicationBus,
    DomainRandomizationConfig,
    EpisodicMemory,
    Evolver,
    GeminiPolicy,
    GeneticAlgorithm,
    MAPElites,
    MorphologyGenome,
    PointNavigation,
    PPOPolicy,
    ReplayBuffer,
    SACPolicy,
    SquashedGaussianActor,
    SyncVectorEnv,
    TwinQCritic,
    WorkingMemory,
    make_vec,
)
from agentforge.core import AgentContext


class TestDeepRLEngine(unittest.TestCase):
    """Verify Deep RL models, buffers, and vectorized wrappers."""

    def test_actor_critic_shapes(self):
        ac_cont = ActorCritic(obs_dim=6, act_dim=2, continuous=True)
        x = torch.randn(4, 6)
        act, logp, ent, val = ac_cont.get_action_and_value(x)
        self.assertEqual(act.shape, (4, 2))
        self.assertEqual(logp.shape, (4,))
        self.assertEqual(ent.shape, (4,))
        self.assertEqual(val.shape, (4,))

        ac_disc = ActorCritic(obs_dim=6, act_dim=4, continuous=False)
        act, logp, ent, val = ac_disc.get_action_and_value(x)
        self.assertEqual(act.shape, (4,))
        self.assertEqual(logp.shape, (4,))

    def test_sac_networks_and_buffer(self):
        actor = SquashedGaussianActor(obs_dim=4, act_dim=2)
        critic = TwinQCritic(obs_dim=4, act_dim=2)
        obs = torch.randn(8, 4)
        act, logp = actor(obs)
        self.assertEqual(act.shape, (8, 2))
        self.assertEqual(logp.shape, (8, 1))

        q1, q2 = critic(obs, act)
        self.assertEqual(q1.shape, (8, 1))
        self.assertEqual(q2.shape, (8, 1))

        buf = ReplayBuffer(obs_dim=4, act_dim=2, capacity=100)
        buf.store(np.zeros(4), np.zeros(2), 1.0, np.ones(4), False)
        self.assertEqual(buf.size, 1)
        batch = buf.sample_batch(1)
        self.assertEqual(batch["obs"].shape, (1, 4))

    def test_sync_vector_env(self):
        vec = make_vec(lambda: PointNavigation(), n_envs=3)
        self.assertEqual(vec.num_envs, 3)
        obs, infos = vec.reset(seed=10)
        self.assertEqual(obs.shape, (3, 4))
        self.assertEqual(len(infos), 3)

        next_obs, rews, terms, truncs, infos = vec.step([[0.1, -0.1], [0.0, 0.5], [-0.5, 0.0]])
        self.assertEqual(next_obs.shape, (3, 4))
        self.assertEqual(rews.shape, (3,))
        self.assertEqual(terms.shape, (3,))
        vec.close()


class TestEvolutionaryEngine(unittest.TestCase):
    """Verify CMA-ES, GA, MAP-Elites, and procedural morphology."""

    def test_cma_es_sphere(self):
        # Minimize sphere function f(x) = sum(x^2), so maximize -sum(x^2)
        cma = CMAES(mean=[3.0, -3.0], sigma=0.5, seed=42)
        for _ in range(15):
            sols = cma.ask()
            fits = [-float(np.sum(s ** 2)) for s in sols]
            cma.tell(sols, fits)
        # Verify adaptation moved toward 0
        self.assertGreater(cma.best_fitness, -1.0)

    def test_genetic_algorithm(self):
        ga = GeneticAlgorithm(dim=2, bounds=([-5.0, -5.0], [5.0, 5.0]), population_size=20, seed=42)
        for _ in range(10):
            sols = ga.ask()
            fits = [-float(np.sum(s ** 2)) for s in sols]
            ga.tell(fits)
        self.assertGreater(ga.best_fitness, -10.0)

    def test_map_elites(self):
        me = MAPElites(dim=2, bounds=([-1.0, -1.0], [1.0, 1.0]), descriptor_ranges=[(0.0, 1.0)], bins=[5], seed=42)
        me.run(lambda x: (-float(np.sum(x ** 2)), [float(abs(x[0]))]), iterations=30, initial_random_samples=10)
        self.assertGreater(me.coverage, 0.0)
        best = me.get_best()
        self.assertIsNotNone(best)

    def test_morphology_compiler_mujoco(self):
        import mujoco
        genome = MorphologyGenome(trunk_length=0.6, num_limbs=4, limb_length_1=0.25, limb_length_2=0.25)
        xml = genome.to_mjcf("test_creature")
        self.assertIn("limb_3_lower", xml)
        model = mujoco.MjModel.from_xml_string(xml)
        self.assertGreater(model.nu, 0)
        self.assertGreater(model.nq, 0)


class TestCognitiveAgentAndMemory(unittest.TestCase):
    """Verify cognitive memory, reflections, and multi-agent communication."""

    def test_episodic_memory_ranking_and_reflection(self):
        mem = EpisodicMemory(capacity=50)
        mem.record("Agent found water source near river", importance=9.0, tags=("water", "resource"))
        mem.record("Trivial pebble observed", importance=1.0, tags=("scenery",))

        retrieved = mem.retrieve("water river", top_k=1)
        self.assertEqual(len(retrieved), 1)
        self.assertIn("water", retrieved[0].content)

        # Trigger reflection
        for i in range(15):
            mem.record(f"Economic trade transaction #{i}", importance=5.0, tags=("trade",))
        reflection = mem.reflect(threshold=15)
        self.assertIsNotNone(reflection)
        self.assertIn("trade", reflection.lower())

    def test_communication_bus_spatial_and_direct(self):
        bus = CommunicationBus()
        bus.register_agent("alice", initial_position=(0.0, 0.0))
        bus.register_agent("bob", initial_position=(1.0, 0.0))
        bus.register_agent("carol", initial_position=(10.0, 10.0))

        # Direct
        bus.send_direct("alice", "bob", "secret rendezvous")
        inbox_bob = bus.poll_inbox("bob")
        self.assertEqual(len(inbox_bob), 1)
        self.assertEqual(inbox_bob[0].content, "secret rendezvous")

        # Spatial broadcast with radius 2.0 (reaches Bob, misses Carol)
        bus.broadcast_spatial("alice", radius=2.0, content="nearby alarm")
        inbox_bob2 = bus.poll_inbox("bob")
        inbox_carol = bus.poll_inbox("carol")
        self.assertEqual(len(inbox_bob2), 1)
        self.assertEqual(len(inbox_carol), 0)

    def test_cognitive_agent_cycle(self):
        bus = CommunicationBus()
        agent = CognitiveAgent(
            "explorer",
            GeminiPolicy(allowed_actions=["FORWARD", "TURN_LEFT", "REST"]),
            communication_bus=bus,
        )
        ctx = AgentContext("explorer", 42, 1)
        dec = agent.step({"sensor_readings": [0.5, 0.2]}, ctx)
        self.assertIn(dec.action, ["FORWARD", "TURN_LEFT", "REST"])
        self.assertGreaterEqual(len(agent.episodic_memory.memories), 1)


class TestAutoMuJoCoEnv(unittest.TestCase):
    """Verify autonomous MuJoCo binding."""

    def test_auto_deduction(self):
        cartpole_xml = """<mujoco model="test_cp">
          <worldbody>
            <geom name="floor" type="plane" size="2 2 0.1"/>
            <body name="cart" pos="0 0 0.1">
              <joint name="slide" type="slide" axis="1 0 0" range="-1 1"/>
              <geom type="box" size="0.1 0.1 0.05"/>
            </body>
          </worldbody>
          <actuator><motor joint="slide" ctrlrange="-5 5"/></actuator>
        </mujoco>"""
        env = AutoMuJoCoEnv(
            cartpole_xml,
            domain_randomization=DomainRandomizationConfig(randomize_friction=True),
        )
        self.assertEqual(env.act_dim, 1)
        self.assertGreaterEqual(env.obs_dim, 2)
        obs, info = env.reset(seed=12)
        self.assertEqual(len(obs), env.obs_dim)
        res = env.step([0.5])
        self.assertFalse(res.terminated)
        env.close()


if __name__ == "__main__":
    unittest.main()
