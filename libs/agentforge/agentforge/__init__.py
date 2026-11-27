"""Python-first agentic simulation and reinforcement-learning toolkit."""
import importlib
from importlib.util import find_spec

from .adapters import AutoMuJoCoEnv, DomainRandomizationConfig, record_rollout_replay, to_gymnasium, to_pettingzoo_parallel
from .agents import AgenticPolicy, LLMPolicy, LearnedPolicy, RandomPolicy, RulePolicy, ToolSpec
from .cognitive import CognitiveAgent, GeminiPolicy
from .communication import CommunicationBus, Message
from .core import Agent, AgentContext, Decision, EpisodeResult, MultiAgentEnvironment, Policy, StepResult
from .envs import BipedTerrain, GridEvacuation, GridNavigation, PointNavigation
from .envs.mujoco import MuJoCoControlEnv
from .evolve import (
    CMAES,
    Elite,
    EvolutionOutcome,
    Evolver,
    GeneticAlgorithm,
    MAPElites,
    MorphologyGenome,
    cma_es_optimize,
    evaluate_creature_locomotion,
    ga_optimize,
)
from .memory import EpisodicMemory, MemoryItem, WorkingMemory
from .results import SimulationBatch, SimulationResult
from .rl import (
    AsyncVectorEnv,
    EvaluationSummary,
    QLearningPolicy,
    QLearningTrainer,
    RLTask,
    SyncVectorEnv,
    TrainingOutcome,
    VectorEnv,
    evaluate,
    make_vec,
)
from .simulation import Simulation

_LAZY_RL = {
    "ActorCritic": ".rl.ppo",
    "PPOPolicy": ".rl.ppo",
    "PPOTrainer": ".rl.ppo",
    "ReplayBuffer": ".rl.sac",
    "SACPolicy": ".rl.sac",
    "SACTrainer": ".rl.sac",
    "SquashedGaussianActor": ".rl.sac",
    "TwinQCritic": ".rl.sac",
    "SB3Policy": ".rl.sb3",
    "SB3Trainer": ".rl.sb3",
}


def __getattr__(name: str):
    mod_rel = _LAZY_RL.get(name)
    if mod_rel is None:
        raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
    try:
        mod = importlib.import_module(mod_rel, __name__)
    except ImportError as exc:
        if "torch" in str(exc):
            raise ImportError(
                f"{name} requires PyTorch ('torch'), which is not installed in this environment. "
                "Use QLearningTrainer ('q_learning'), CMAES, GeneticAlgorithm, or MAPElites instead."
            ) from exc
        raise
    val = getattr(mod, name)
    globals()[name] = val
    return val


def capabilities() -> dict:
    """Describe the capabilities importable in the current Python environment."""
    return {
        "world_agents": ["rule", "callback_llm", "agentic_tool_loop", "learned_policy", "cognitive_agent", "gemini_policy"],
        "cognitive_architecture": {"working_memory": True, "episodic_memory": True, "reflection": True, "communication_bus": True},
        "multi_agent_runtime": {"simultaneous_actions": True, "seeded": True, "replay_trace": True},
        "evolutionary_morphology": {"algorithms": ["CMA-ES", "GA", "MAP-Elites"], "creature_coevolution": True, "procedural_mjcf": True},
        "environments": ["BipedTerrain", "GridEvacuation", "GridNavigation", "MuJoCoControlEnv", "AutoMuJoCoEnv", "PointNavigation"],
        "physics": {"adapter_available": True, "mujoco_installed": bool(find_spec("mujoco")), "headless_visualizer": True},
        "multiagent_adapter": {"pettingzoo_installed": bool(find_spec("pettingzoo"))},
        "reinforcement_learning": {
            "native_pytorch": ["PPO", "SAC"],
            "vectorization": ["SyncVectorEnv", "AsyncVectorEnv"],
            "tabular": ["q_learning"],
            "stable_baselines3": (
                ["PPO", "A2C", "DQN", "SAC", "TD3", "DDPG"]
                if find_spec("stable_baselines3") else "install agentic-rl[rl] to enable"
            ),
            "gymnasium": bool(find_spec("gymnasium")),
        },
        "llm_provider": "Gemini native REST with offline heuristic fallback; AgenticPolicy exposes registered local tools",
    }


__all__ = [
    "ActorCritic",
    "Agent",
    "AgentContext",
    "AgenticPolicy",
    "AsyncVectorEnv",
    "AutoMuJoCoEnv",
    "BipedTerrain",
    "CMAES",
    "CognitiveAgent",
    "CommunicationBus",
    "Decision",
    "DomainRandomizationConfig",
    "Elite",
    "EpisodeResult",
    "EpisodicMemory",
    "EvaluationSummary",
    "EvolutionOutcome",
    "Evolver",
    "GeminiPolicy",
    "GeneticAlgorithm",
    "GridEvacuation",
    "GridNavigation",
    "LLMPolicy",
    "LearnedPolicy",
    "MAPElites",
    "MemoryItem",
    "Message",
    "MorphologyGenome",
    "MultiAgentEnvironment",
    "MuJoCoControlEnv",
    "PPOPolicy",
    "PPOTrainer",
    "PointNavigation",
    "Policy",
    "QLearningPolicy",
    "QLearningTrainer",
    "RLTask",
    "RandomPolicy",
    "ReplayBuffer",
    "RulePolicy",
    "SACPolicy",
    "SACTrainer",
    "SB3Policy",
    "SB3Trainer",
    "Simulation",
    "SimulationBatch",
    "SimulationResult",
    "SquashedGaussianActor",
    "StepResult",
    "SyncVectorEnv",
    "ToolSpec",
    "TrainingOutcome",
    "TwinQCritic",
    "VectorEnv",
    "WorkingMemory",
    "capabilities",
    "cma_es_optimize",
    "evaluate",
    "evaluate_creature_locomotion",
    "ga_optimize",
    "make_vec",
    "record_rollout_replay",
    "to_gymnasium",
    "to_pettingzoo_parallel",
]

