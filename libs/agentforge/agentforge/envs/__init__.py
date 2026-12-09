"""Small reference environments for learning and multi-agent experiments."""
from .biped import BipedTerrain
from .grid import GridEvacuation, GridNavigation
from .mujoco import MuJoCoControlEnv
from .navigation import PointNavigation
from . import terrain_driving

__all__ = ["BipedTerrain", "GridEvacuation", "GridNavigation", "MuJoCoControlEnv", "PointNavigation", "terrain_driving"]

