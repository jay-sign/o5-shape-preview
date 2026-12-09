"""Evolutionary optimization, Quality-Diversity, and creature morphology co-evolution."""
from .cma_es import CMAES, cma_es_optimize
from .evolver import EvolutionOutcome, Evolver
from .ga import GeneticAlgorithm, ga_optimize
from .map_elites import Elite, MAPElites
from .morphology import MorphologyGenome, evaluate_creature_locomotion
from . import creatures, slime

__all__ = [
    "CMAES",
    "Elite",
    "EvolutionOutcome",
    "Evolver",
    "GeneticAlgorithm",
    "MAPElites",
    "MorphologyGenome",
    "cma_es_optimize",
    "creatures",
    "evaluate_creature_locomotion",
    "ga_optimize",
    "slime",
]
