import json

import pytest

from project import Project
from tools.execution_tools import run_evaluations
from tools.tool_scope import tool_scope

PLAN = "# Plan\n\n```yaml budget\nmax_runs: 10\nmax_wall_clock_min: 0.05\n```\n"
EVALS = json.dumps([{"candidate": {"x": 2}, "scenario": {}, "seed": 1}, {"candidate": {"x": 3}, "scenario": {}, "seed": 2}])


@pytest.fixture
def exp(tmp_path):
    pr = Project(tmp_path / "proj")
    e = pr.experiment(prompt="t")
    (e.dir / "experiment.md").write_text(PLAN)
    saved = dict(tool_scope.__dict__)
    tool_scope.set_context(project=pr, experiment=e)
    yield pr, e
    tool_scope.__dict__.clear()
    tool_scope.__dict__.update(saved)
    for name, value in list(tool_scope.__dict__.items()):
        if name.startswith('_bound_'):
            value.set(None)


def test_runs_and_records(exp):
    _, e = exp
    (e.dir / "simulation.py").write_text("def evaluate(c, s, seed, run):\n    run.metric('y', c['x']**2)\n")
    out = run_evaluations(EVALS)
    assert out["success"] is True, out
    assert [r["metrics"]["y"] for r in out["records"]] == [4, 9]
    assert len((e.dir / "runs.jsonl").read_text().splitlines()) == 2


def test_failed_evaluation_is_a_record_not_a_crash(exp):
    _, e = exp
    (e.dir / "simulation.py").write_text("def evaluate(c, s, seed, run):\n    raise ValueError('boom')\n")
    out = run_evaluations(EVALS)
    assert out["success"] is True and all(r["status"] == "failed" for r in out["records"])


def test_syntax_error_is_reported(exp):
    _, e = exp
    (e.dir / "simulation.py").write_text("def evaluate(:\n")
    out = run_evaluations(EVALS)
    assert all(r["status"] == "failed" and "SyntaxError" in r["error"] for r in out["records"]), out


def test_hard_crash_does_not_kill_host(exp):
    _, e = exp
    (e.dir / "simulation.py").write_text("import os\ndef evaluate(c, s, seed, run):\n    os._exit(3)\n")
    out = run_evaluations(EVALS)
    assert out["success"] is False and "exit 3" in out["error"]


def test_cannot_write_outside_experiment(exp):
    pr, e = exp
    leak = pr.dir / "leak.txt"
    (e.dir / "simulation.py").write_text(f"def evaluate(c, s, seed, run):\n    open({str(leak)!r}, 'w').write('x')\n")
    out = run_evaluations(EVALS)
    assert not leak.exists()
    assert all(r["status"] == "failed" and "o5-guard" in (r["error"] or "") for r in out["records"]), out
