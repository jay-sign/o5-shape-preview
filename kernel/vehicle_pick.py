"""Choose the vehicle object in a scene by name, without bpy (so it can be tested).

The old regex matched "car" inside "Carbon", which picked a debris shard as the car. Names are split into words
(camelCase, digits and punctuation are boundaries) and compared as whole words.
"""
from __future__ import annotations

import re

VEHICLE_WORDS = {"car", "cars", "vehicle", "van", "truck", "bus", "camper", "campervan", "rv", "jeep", "suv", "taxi", "sedan", "coupe",
                 "pickup", "lorry", "automobile", "rover", "tank", "buggy", "kart", "cab", "chassis"}
WEAK_WORDS = {"body"}                       # "Body" alone is too generic to trust unless nothing better exists
NOT_VEHICLE = {"wheel", "tire", "tyre", "hubcap", "rim", "window", "glass", "door", "light", "mirror", "plate", "shard", "shards",
               "debris", "rubble", "crash", "wreck", "ground", "road", "terrain", "sky", "carbon", "carpet", "cargo", "card", "cart", "carve"}


def words(name: str) -> list[str]:
    spaced = re.sub(r"(?<=[a-z0-9])(?=[A-Z])", " ", name)
    return [w.lower() for w in re.split(r"[^A-Za-z0-9]+", spaced) if w]


def pick_vehicle(candidates: list[dict], subject: str = "auto") -> tuple[dict | None, str]:
    """candidates: [{"name": str, "volume": float}]. Returns (chosen, how). `how` explains the choice for the report."""
    if subject and subject.lower() != "auto":
        s = subject.lower()
        exact = [c for c in candidates if c["name"].lower() == s]
        part = [c for c in candidates if s in c["name"].lower()]
        pool = exact or part
        if pool:
            return max(pool, key=lambda c: c.get("volume", 0.0)), f"matched the requested subject '{subject}'"
        return None, f"no object matches the requested subject '{subject}'"
    strong, weak = [], []
    for c in candidates:
        ws = set(words(c["name"]))
        if ws & NOT_VEHICLE and not (ws & VEHICLE_WORDS):
            continue
        if ws & VEHICLE_WORDS:
            strong.append(c)
        elif ws & WEAK_WORDS:
            weak.append(c)
    pool = strong or weak
    if not pool:
        return None, "no object name looks like a vehicle"
    return max(pool, key=lambda c: c.get("volume", 0.0)), "chose the largest object whose name contains a vehicle word"
