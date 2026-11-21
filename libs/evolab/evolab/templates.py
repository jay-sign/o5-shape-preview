"""Ready-made experiments. Each returns an ``Experiment`` you can train as-is or take apart and change."""
from __future__ import annotations

from . import stats as st
from .brain import Brain
from .engine import OpenConfig
from .experiment import Experiment
from .world import ANY, World


def maze_runner(seed=None, corridor=2) -> Experiment:
    w = World(40, 26, seed=seed)
    wall = w.add("Wall", solid=True)
    goal = w.maze(wall, corridor=corridor)
    a = w.species("Runner", count=150)
    a.require(st.ends_on(goal)).prefer(-st.first_reach(goal))
    return Experiment(w, Brain(hidden=(8,), position=False, compass=[goal]), steps=700, seed=seed)


def predators_and_prey(seed=None) -> Experiment:
    w = World(40, 26, seed=seed)
    wall = w.add("Wall", solid=True)
    w.border(wall); w.fill(wall, (12, 6, 13, 13)); w.fill(wall, (26, 12, 27, 19))
    prey = w.species("Prey", count=50, color="#3D5BD9")
    pred = w.species("Predator", count=14, speed=0.85, color="#E2552D")
    w.interact(pred, prey, kill=True)
    pred.require(st.caught(prey) >= 2).prefer(st.caught(prey))
    prey.require(st.alive()).prefer(st.distance())
    return Experiment(w, Brain(position=False, compass=[prey, pred]), steps=300, seed=seed)


def flocking(seed=None) -> Experiment:
    w = World(40, 26, seed=seed)
    wall = w.add("Wall", solid=True)
    w.border(wall)
    b = w.species("Bird", count=60)
    b.require(st.time_near(b) >= 70, st.distance() >= 50).prefer(st.time_near(b), st.distance())
    return Experiment(w, Brain(position=False, compass=[b]), steps=300, seed=seed)


def survival_economy(seed=None) -> Experiment:
    w = World(40, 26, energy=True, drain=0.3, seed=seed)
    wall = w.add("Wall", solid=True)
    food = w.add("Food", edible=True, energy=40, regrow=120, color="#1E9E78")
    w.border(wall); w.scatter(food, 80)
    w.species("Forager", count=40, color="#3D5BD9")
    return Experiment(w, Brain(position=False, energy=True), mode="open", open=OpenConfig(140, 60, 140, 8), seed=seed)


def key_and_door(seed=None) -> Experiment:
    w = World(40, 26, seed=seed)
    wall = w.add("Wall", solid=True)
    key = w.add("Key", color="#D79B14")
    door = w.add("Door", solid=True, color="#8A5CC2", unlocked_by=key)
    goal = w.add("Goal", floor=True, color="#1E9E78")
    w.border(wall); w.fill(wall, (19, 1, 20, 24)); w.fill(door, (19, 11, 20, 14))
    for x, y in [(8, 6), (10, 20), (14, 12), (5, 14)]: w.put(key, x, y)
    w.fill(goal, (w.W - 6, 1, w.W - 2, w.H - 2)); w.start_area((2, 2, 6, 6))
    e = w.species("Explorer", count=120)
    e.require(st.touches(key) >= 1, st.ends_on(goal)).prefer(-st.first_reach(goal))
    return Experiment(w, Brain(position=False, compass=[key, goal]), steps=500, seed=seed)


def left_side_survives(seed=None) -> Experiment:
    w = World(40, 26, seed=seed)
    wall = w.add("Wall", solid=True)
    zone = w.add("Left half", floor=True, color="#1E9E78")
    w.border(wall); w.fill(zone, (1, 1, w.W // 2 - 1, w.H - 2))
    a = w.species("Agent", count=100)
    a.require(st.alive(), st.ends_on(zone))
    return Experiment(w, Brain(), steps=300, seed=seed)


def forage_and_avoid_poison(seed=None) -> Experiment:
    w = World(40, 26, energy=True, drain=0.3, seed=seed)
    wall = w.add("Wall", solid=True)
    food = w.add("Food", edible=True, energy=40, regrow=100, color="#1E9E78")
    poison = w.add("Poison", edible=True, energy=-40, regrow=100, color="#8A5CC2")
    w.border(wall); w.scatter(food, 90); w.scatter(poison, 45)
    a = w.species("Forager", count=60)
    a.require(st.alive(), st.touches(food) >= 2).prefer(st.touches(food), -st.touches(poison))
    return Experiment(w, Brain(position=False, energy=True), steps=400, seed=seed)


ALL = dict(maze_runner=maze_runner, predators_and_prey=predators_and_prey, flocking=flocking,
           survival_economy=survival_economy, key_and_door=key_and_door, left_side_survives=left_side_survives,
           forage_and_avoid_poison=forage_and_avoid_poison)
