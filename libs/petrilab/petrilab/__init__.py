"""petrilab: build worlds, define selection, evolve brains, watch and play with the result."""
from .brain import Action, Brain, Sense, action, sense
from .body import Body, Trait, traits
from .morphology import Morphology
from .study import Study
from .engine import OpenConfig, Sim
from .experiment import Experiment
from .stats import (alive, caught, custom, distance, distance_to, ends_on, energy, final_x, final_y, first_reach, less,
                    lifetime, more, time_near, time_on, touches)
from .world import Material, Species, World
from . import models, templates

__version__ = "0.1.0"
__all__ = ["Study", "Morphology", "Body", "Trait", "traits", "Brain", "Sense", "Action", "sense", "action", "models", "Experiment", "OpenConfig", "Sim", "World", "Material", "Species", "templates",
           "alive", "custom", "lifetime", "distance", "final_x", "final_y", "energy", "caught", "time_near", "ends_on",
           "time_on", "touches", "first_reach", "distance_to", "more", "less"]
