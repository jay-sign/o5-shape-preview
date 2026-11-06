"""Tested building blocks for experiment overlays. Inside experiment.py:

    from o5.parts import domino_chain, line_path, shear_building, ground_shaker, payload_container, ramp, hinged_bell, measure

Every builder takes the MjSpec from build(spec, candidate, rng) and returns names/handles you need in the hooks. Each one has been
simulated and checked against a known behaviour (tests/test_parts.py), so prefer them to raw MJCF: fewer setup bugs, fewer wasted runs.
"""
from .paths import line_path, arc_path, polyline_path
from .shapes import (domino_chain, ramp, shear_building, ground_shaker, shake, payload_container, hinged_bell, hanging_log, ball, box)
from . import measure

__all__ = ["domino_chain", "ramp", "shear_building", "ground_shaker", "shake", "payload_container", "hinged_bell", "hanging_log", "ball", "box",
           "line_path", "arc_path", "polyline_path", "measure"]
