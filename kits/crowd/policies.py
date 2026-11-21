"""Movement policies for people in an agentforge GridEvacuation."""
from __future__ import annotations

from collections import deque

_MOVES = (("up", (-1, 0)), ("right", (0, 1)), ("down", (1, 0)), ("left", (0, -1)))


def _legal(obs, avoid_people=True):
    row, col = obs["position"]
    h, w = obs["grid_size"]
    walls = {tuple(c) for c in obs["walls"]}
    people = {tuple(p["position"]) for p in obs["other_agents"] if not p["evacuated"]} if avoid_people else set()
    out = []
    for name, (dr, dc) in _MOVES:
        t = (row + dr, col + dc)
        if 0 <= t[0] < h and 0 <= t[1] < w and t not in walls and t not in people:
            out.append((name, t))
    return out


def greedy(obs, _ctx):
    """Step to the neighbouring cell nearest the exit (Manhattan). Cheap, and it can jam behind walls."""
    ex = obs["exit"]
    legal = [(abs(t[0] - ex[0]) + abs(t[1] - ex[1]), n) for n, t in _legal(obs)]
    return min(legal, default=(0, "wait"))[1]


def shortest_path(obs, _ctx):
    """Breadth-first search around walls to the exit, treating people as moving obstacles only for the first step."""
    h, w = obs["grid_size"]
    walls = {tuple(c) for c in obs["walls"]}
    goal, start = tuple(obs["exit"]), tuple(obs["position"])
    dist = {goal: 0}
    q = deque([goal])
    while q:
        r, c = q.popleft()
        for _, (dr, dc) in _MOVES:
            n = (r + dr, c + dc)
            if 0 <= n[0] < h and 0 <= n[1] < w and n not in walls and n not in dist:
                dist[n] = dist[(r, c)] + 1; q.append(n)
    best = [(dist.get(t, 10 ** 6), n) for n, t in _legal(obs)]
    return min(best, default=(0, "wait"))[1] if best else "wait"


POLICIES = {"greedy": greedy, "shortest_path": shortest_path}


def layout(kind: str, width: int, height: int) -> set:
    """Wall layouts: none, pillars, partition (a wall with one gap), corridor (two long walls)."""
    walls = set()
    if kind == "pillars":
        walls = {(r, c) for r in range(2, height - 1, 3) for c in range(2, width - 2, 3)}
    elif kind == "partition":
        mid = width // 2
        walls = {(r, mid) for r in range(height) if r != height - 2}
    elif kind == "corridor":
        walls = {(r, c) for c in range(1, width - 1) for r in (height // 3, 2 * height // 3) if not (c > width - 4)}
    return walls
