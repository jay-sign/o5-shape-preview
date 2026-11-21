from ..base import Kit, register
from .check import check_course

KIT = register(Kit("robot", "Humanoid robot courses", check=check_course, tags=("robot", "humanoid", "walk", "race", "locomotion")))
