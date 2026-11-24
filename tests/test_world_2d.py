import numpy as np
import pytest
from PIL import Image

from kernel import world_2d
from kernel.world_manifest import detect_forms, load_manifest


def _walkable(png, plan):
    s = world_2d.PX_PER_M
    a = np.array(Image.open(png).convert("RGB"))
    blocked = {tuple(int(world_2d.COLOURS[r][i:i + 2], 16) for i in (1, 3, 5)) for r in ("wall", "water", "rock", "building")}
    h, w = plan.height, plan.width
    ok = np.ones((h, w), bool)
    for y in range(h):
        for x in range(w):
            ok[y, x] = tuple(a[y * s + s // 2, x * s + s // 2]) not in blocked
    return ok


def _connected(ok, a, b):
    from collections import deque
    start, goal = (int(a[1]), int(a[0])), (int(b[1]), int(b[0]))
    seen, q = {start}, deque([start])
    while q:
        y, x = q.popleft()
        if (y, x) == goal:
            return True
        for dy, dx in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            ny, nx = y + dy, x + dx
            if 0 <= ny < ok.shape[0] and 0 <= nx < ok.shape[1] and ok[ny, nx] and (ny, nx) not in seen:
                seen.add((ny, nx)); q.append((ny, nx))
    return False


@pytest.mark.parametrize("kind", ["maze", "rooms", "streets"])
@pytest.mark.parametrize("seed", range(6))
def test_start_and_goal_are_connected(tmp_path, kind, seed):
    plan = world_2d.generate(kind, seed, 40, 30)
    world_2d.write(plan, tmp_path)
    assert _connected(_walkable(tmp_path / "world.png", plan), plan.start, plan.goal), (kind, seed)


def test_same_seed_same_world_and_different_seed_differs(tmp_path):
    a, b, c = (world_2d.generate("terrain", s, 30, 30) for s in (1, 1, 2))
    assert world_2d.svg(a) == world_2d.svg(b) != world_2d.svg(c)


def test_writes_both_forms_and_a_2d_manifest_in_metres(tmp_path):
    plan = world_2d.generate("rooms", 0, 36, 24)
    forms = world_2d.write(plan, tmp_path)
    assert forms == detect_forms(tmp_path) == {"raster2d": "world.png", "svg2d": "world.svg"}
    m = load_manifest(tmp_path)
    assert m.dimension == "2d" and m.units["length"] == "m" and m.bounds["max"] == [36.0, 24.0]
    assert any(e.role == "wall" for e in m.entities) and any(e.role == "goal" for e in m.entities)
    assert Image.open(tmp_path / "world.png").size == (36 * world_2d.PX_PER_M, 24 * world_2d.PX_PER_M)
    assert 'viewBox="0 0 36 24"' in (tmp_path / "world.svg").read_text()


@pytest.mark.parametrize("kw", [dict(kind="castle"), dict(cols=3), dict(rows=500)])
def test_bad_input_is_refused(kw):
    with pytest.raises(ValueError):
        world_2d.generate(**kw)
