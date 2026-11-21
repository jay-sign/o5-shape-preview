"""Simulation, Reinforcement Learning, Evolution, and Cognitive Agent runtime bridge.

Exposes the full agentforge suite directly inside kernel.sim for convenient imports:
  from kernel import sim
  from kernel.sim import AutoMuJoCoEnv, RLTask, Evolver, CognitiveAgent
"""
from __future__ import annotations

import sys

try:
    import agentforge as _arl
    from agentforge import (
        ActorCritic,
        Agent,
        AgentContext,
        AgenticPolicy,
        AsyncVectorEnv,
        AutoMuJoCoEnv,
        BipedTerrain,
        CMAES,
        CognitiveAgent,
        CommunicationBus,
        Decision,
        DomainRandomizationConfig,
        Elite,
        EpisodeResult,
        EpisodicMemory,
        EvaluationSummary,
        EvolutionOutcome,
        Evolver,
        GeminiPolicy,
        GeneticAlgorithm,
        GridEvacuation,
        GridNavigation,
        LLMPolicy,
        LearnedPolicy,
        MAPElites,
        MemoryItem,
        Message,
        MorphologyGenome,
        MultiAgentEnvironment,
        MuJoCoControlEnv,
        PPOPolicy,
        PPOTrainer,
        PointNavigation,
        Policy,
        QLearningPolicy,
        QLearningTrainer,
        RLTask,
        RandomPolicy,
        ReplayBuffer,
        RulePolicy,
        SACPolicy,
        SACTrainer,
        Simulation,
        SimulationBatch,
        SimulationResult,
        SquashedGaussianActor,
        StepResult,
        SyncVectorEnv,
        ToolSpec,
        TrainingOutcome,
        TwinQCritic,
        VectorEnv,
        WorkingMemory,
        capabilities,
        cma_es_optimize,
        evaluate,
        evaluate_creature_locomotion,
        ga_optimize,
        make_vec,
        record_rollout_replay,
        to_gymnasium,
        to_pettingzoo_parallel,
    )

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
except ImportError as exc:
    import warnings
    warnings.warn(f"agentforge could not be imported ({exc}). Install its requirements (torch, gymnasium, stable-baselines3) so training workflows use it.", RuntimeWarning, stacklevel=2)

# Urban & Geospatial Simulation runtime bridge
try:
    from . import urban
    from .urban import (
        City,
        Comparison,
        city_to_mujoco_xml,
        compare_layouts,
    )
    if "__all__" in locals():
        __all__.extend([
            "City",
            "Comparison",
            "city_to_mujoco_xml",
            "compare_layouts",
            "urban",
        ])
    else:
        __all__ = [
            "City",
            "Comparison",
            "city_to_mujoco_xml",
            "compare_layouts",
            "urban",
        ]
except ImportError:
    urban = None
