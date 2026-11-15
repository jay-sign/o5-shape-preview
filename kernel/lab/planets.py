"""First-order physiology proxy: what happens to an unprotected (or suited) human on each world.

This is a screening model, NOT medical advice or a validated physiological simulation. Each hazard is
reduced to a published-threshold style rule so differences between worlds are explainable.
"""
from __future__ import annotations

from dataclasses import dataclass
import math

import numpy as np


@dataclass
class World:
    name: str
    gravity: float           # m/s^2
    pressure_kpa: float      # surface pressure
    temp_c: float            # mean surface temperature
    o2_frac: float           # O2 mole fraction
    co2_frac: float = 0.0004
    toxic: float = 0.0       # 0..1 qualitative toxicity of atmosphere/surface chemistry
    radiation: float = 1.0   # relative to Earth surface
    note: str = ""


SOLAR_SYSTEM = [
    World("Mercury", 3.70, 0.0, 167, 0.0, 0.0, 0.2, 40, "no atmosphere; day/night swing -180..430 C"),
    World("Venus", 8.87, 9200.0, 464, 0.0, 0.965, 1.0, 1.0, "96% CO2, sulfuric acid clouds"),
    World("Earth", 9.81, 101.3, 15, 0.209),
    World("Moon", 1.62, 0.0, -20, 0.0, 0.0, 0.1, 60),
    World("Mars", 3.71, 0.6, -63, 0.0013, 0.95, 0.3, 40, "95% CO2 thin atmosphere"),
    World("Jupiter (cloud tops)", 24.8, 100.0, -108, 0.0, 0.0, 1.0, 100, "no surface; H2/He, extreme radiation"),
    World("Saturn (cloud tops)", 10.4, 100.0, -139, 0.0, 0.0, 1.0, 8, "no surface; H2/He"),
    World("Titan", 1.35, 146.7, -179, 0.0, 0.0, 0.8, 1.0, "N2/CH4 atmosphere, dense and cryogenic"),
    World("Uranus (cloud tops)", 8.87, 100.0, -195, 0.0, 0.0, 1.0, 2),
    World("Neptune (cloud tops)", 11.15, 100.0, -200, 0.0, 0.0, 1.0, 2),
]


def assess(w: World, suit: bool = False) -> dict:
    """Return hazard scores in 0..1 (1 = lethal within minutes) and a time-to-incapacitation estimate."""
    po2 = w.pressure_kpa * w.o2_frac
    hazards = {}
    # Oxygen: sea-level pO2 = 21.2 kPa; <16 impaired, <10 severe, <6.3 (Armstrong) unconscious in ~15 s.
    hazards["hypoxia"] = float(np.clip((16 - po2) / 10, 0, 1)) if po2 < 16 else 0.0
    if w.pressure_kpa < 6.3:
        hazards["decompression"] = 1.0 if w.pressure_kpa < 0.5 else 0.8
    elif w.pressure_kpa > 400:
        hazards["decompression"] = float(np.clip((w.pressure_kpa - 400) / 4000, 0.3, 1.0))
    else:
        hazards["decompression"] = 0.0
    hazards["hypercapnia"] = float(np.clip((w.co2_frac * w.pressure_kpa / 101.3 - 0.01) / 0.07, 0, 1))
    # Thermal: lumped; comfortable ambient ~ 10..35 C for a clothed person; exposure damage grows steeply outside.
    cold = max(0.0, 5 - w.temp_c) / 60.0
    heat = max(0.0, w.temp_c - 40) / 40.0
    if w.pressure_kpa < 1:                         # vacuum: radiative only, slow, so softer
        cold *= 0.5; heat *= 0.7
    hazards["hypothermia"] = float(np.clip(cold, 0, 1))
    hazards["hyperthermia"] = float(np.clip(heat, 0, 1))
    # Gravity: cardiovascular/orthostatic and skeletal-load strain relative to 1 g.
    g_ratio = w.gravity / 9.81
    hazards["gravity_load"] = float(np.clip((g_ratio - 1.2) / 2.0, 0, 1)) if g_ratio > 1 else float(np.clip((0.6 - g_ratio) / 0.8, 0, 0.5))
    hazards["toxicity"] = float(np.clip(w.toxic, 0, 1))
    hazards["radiation"] = float(np.clip(math.log10(max(w.radiation, 1e-3)) / 2.5, 0, 1))
    if suit:
        # a pressurised suit with life support removes most atmosphere/thermal hazards but not gravity/radiation
        for k in ("hypoxia", "decompression", "hypercapnia", "toxicity"):
            hazards[k] *= 0.05
        hazards["hypothermia"] *= 0.2; hazards["hyperthermia"] *= 0.2
    acute = max(hazards[k] for k in ("hypoxia", "decompression", "hypercapnia", "hypothermia", "hyperthermia", "toxicity"))
    priority = {k: i for i, k in enumerate(("hypoxia", "hypercapnia", "toxicity", "hyperthermia", "hypothermia", "decompression", "radiation", "gravity_load"))}
    dominant = max(hazards, key=lambda k: (round(hazards[k], 2), priority[k]))
    if po2 < 6.3 and not suit:
        t_inc = 15.0
        dominant = "decompression" if w.pressure_kpa < 6.3 and w.pressure_kpa < 0.5 else "hypoxia"
    elif acute > 0.9:
        t_inc = 60.0
    elif acute > 0.5:
        t_inc = 600.0
    elif acute > 0.2:
        t_inc = 3600.0 * 6
    else:
        t_inc = float("inf")
    return {"world": w.name, "hazards": hazards, "dominant": dominant, "survivability":
            float(1 - max(acute, hazards["gravity_load"] * 0.7, hazards["radiation"] * 0.5)),
            "time_to_incapacitation_s": t_inc, "pO2_kpa": po2, "weight_kg_for_70kg": 70 * g_ratio}
