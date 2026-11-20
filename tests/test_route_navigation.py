import numpy as np
import pytest

from kernel.lab.route import COURSES, RouteEnv, build_course
from kernel.lab.policy import MLPPolicy


@pytest.mark.parametrize("kind", COURSES)
def test_courses_build_and_env_runs(kind):
    c = build_course(kind, seed=3, laps=2)
    assert len(c.waypoints) >= 5 and c.length() > 10
    e = RouteEnv(c)
    obs = e.reset()
    assert obs.shape == (e.obs_dim,) and np.all(np.isfinite(obs))
    done, steps = False, 0
    while not done and steps < 40:
        obs, r, done, info = e.step([0.6, 0.6]); steps += 1
    assert np.isfinite(r) and "complete" in info and info["x"] >= 0


def test_pursuit_completes_slalom_and_random_policy_does_not():
    e = RouteEnv(build_course("slalom", 0))
    o, done = e.reset(), False
    while not done:
        o, _, done, info = e.step(np.clip([0.8 - 1.1 * o[0], 0.8 + 1.1 * o[0]], -1, 1))
    assert info["complete"] and info["collisions"] == 0
    e2 = RouteEnv(build_course("slalom", 0)); p = MLPPolicy(e2.obs_dim, 2, seed=0)
    o, done = e2.reset(), False
    while not done:
        o, _, done, info = e2.step(p(o))
    assert not info["complete"]


def test_unknown_course_rejected():
    with pytest.raises(ValueError):
        build_course("moon_base")
