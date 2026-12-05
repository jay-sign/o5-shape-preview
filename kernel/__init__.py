"""Shared execution, recording, modelling, and artifact foundations.

The core execution modules deliberately have no optional simulation, machine
learning, or rendering imports.  A project can therefore use a plain Python
experiment without installing MuJoCo, Torch, or video dependencies.
"""

import libs_path  # noqa: F401  (puts libs/ on sys.path and PYTHONPATH)
from .execution import Evaluation, ExecutionBudget, PythonEvaluator, execute
from .plan import ExperimentPlan, PlanError, load_plan
from .run import Run, RunLedger, RunRecord, RunStatus

# Explicit native utility processes retain the core execution/manifest APIs
# without importing optional RL/geospatial engines. Normal app imports retain
# the existing exported runtime.
import os as _os

if _os.environ.get("O5_NATIVE_UTILITY_PROCESS") == "1":
    sim = None
    urban = None
else:
    # Optional simulation, RL, evolution, and cognitive agent runtime
    try:
        from . import sim
        from .sim import (
            AutoMuJoCoEnv,
            CMAES,
            CognitiveAgent,
            CommunicationBus,
            DomainRandomizationConfig,
            Evolver,
            GeminiPolicy,
            GeneticAlgorithm,
            MAPElites,
            MorphologyGenome,
            PPOPolicy,
            PPOTrainer,
            RLTask,
            SACPolicy,
            SACTrainer,
            cma_es_optimize,
            evaluate_creature_locomotion,
            ga_optimize,
            make_vec,
            record_rollout_replay,
        )
    except ImportError:
        sim = None

    # Optional urban and geospatial simulation runtime
    try:
        from . import urban
        from .urban import (
            City,
            Comparison,
            city_to_mujoco_xml,
            compare_layouts,
        )
    except ImportError:
        urban = None

__all__ = [
    "AutoMuJoCoEnv",
    "CMAES",
    "City",
    "CognitiveAgent",
    "CommunicationBus",
    "Comparison",
    "DomainRandomizationConfig",
    "Evaluation",
    "ExecutionBudget",
    "ExperimentPlan",
    "Evolver",
    "GeminiPolicy",
    "GeneticAlgorithm",
    "MAPElites",
    "MorphologyGenome",
    "PPOPolicy",
    "PPOTrainer",
    "PlanError",
    "PythonEvaluator",
    "RLTask",
    "Run",
    "RunLedger",
    "RunRecord",
    "RunStatus",
    "SACPolicy",
    "SACTrainer",
    "city_to_mujoco_xml",
    "cma_es_optimize",
    "compare_layouts",
    "evaluate_creature_locomotion",
    "execute",
    "ga_optimize",
    "load_plan",
    "make_vec",
    "record_rollout_replay",
    "sim",
    "urban",
]

if _os.environ.get("O5_NATIVE_UTILITY_PROCESS") == "1":
    __all__ = [name for name in __all__ if name in globals()]
