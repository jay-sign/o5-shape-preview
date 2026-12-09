"""evolab: build worlds, define selection, evolve brains, watch and play with the result."""
from .brain import Action, Brain, Sense, action, sense
from .body import Body, Trait, traits
from .morphology import Morphology
from .study import Study
from .engine import OpenConfig, Sim
from .experiment import Experiment
from .stats import (alive, caught, custom, distance, distance_to, ends_on, energy, final_x, final_y, first_reach, less,
                    lifetime, more, time_near, time_on, touches)
from .world import Material, Species, World
from .render import render_sim, render_sim_frames, record_mp4, record_gif, get_font
from . import audio, creatures, models, plots, render, templates, theme

__version__ = "0.1.0"
__all__ = ["Study", "Morphology", "Body", "Trait", "traits", "Brain", "Sense", "Action", "sense", "action", "models", "plots", "render", "theme", "templates",
           "audio", "creatures", "Experiment", "OpenConfig", "Sim", "World", "Material", "Species", "render_sim", "render_sim_frames", "record_mp4", "record_gif", "get_font",
           "alive", "custom", "lifetime", "distance", "final_x", "final_y", "energy", "caught", "time_near", "ends_on",
           "time_on", "touches", "first_reach", "distance_to", "more", "less"]
