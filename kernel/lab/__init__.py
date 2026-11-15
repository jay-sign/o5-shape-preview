"""kernel.lab: self-contained simulation engines (numpy/scipy/mujoco only).

These replace the external `agentic_rl` / `urbansim` packages so every workflow
runs from this repo alone. Each module is import-safe (no network, no bpy, no
torch) and deterministic given a seed.

    epidemic   SIR/SEIR + network agent-based outbreaks, interventions, curve fitting
    flood      2D shallow-water inundation over a heightmap with barriers
    traffic    road-network user equilibrium (Frank-Wolfe, BPR) and layout comparison
    evolution  CMA-ES, genetic algorithm, MAP-Elites, parametric creature morphologies
    policy     evolution-strategies policy search for MuJoCo control (RL without torch)
    society    agent-based economy / cooperation under different rule sets
    planets    lumped physiology proxy for a body exposed to different planets
"""
from __future__ import annotations

__all__ = ["epidemic", "flood", "traffic", "evolution", "policy", "society", "planets"]
