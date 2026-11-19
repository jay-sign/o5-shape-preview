import numpy as np
import pytest

mujoco = pytest.importorskip("mujoco")

from kernel import mujoco as km
from kernel.run import Run

WORLD = "<mujoco><option timestep='0.01'/><worldbody><body pos='0 0 1'><freejoint/><geom size='.1'/></body></worldbody></mujoco>"


class FakeRun:
    def __init__(self, d):
        self.experiment_dir, self.run_id, self.world_xml_path = d, "r1", None
        self.metrics, self.attached = {}, {}
    def metric(self, k, v): self.metrics[k] = v
    def attach(self, k, p): self.attached[k] = p


def _sim(tmp_path, **kw):
    w = tmp_path / "w.xml"
    w.write_text(WORLD)
    run = FakeRun(tmp_path)
    out = km.simulate({}, kw.pop("scenario", {}), 0, run, build=lambda *a: None, world_xml_path=w, **kw)
    return run, out


def test_counts_steps_and_ends_trace_on_final_state(tmp_path):
    run, _ = _sim(tmp_path, scenario={"duration_s": 0.5, "trace_interval_s": 0.15})
    assert run.metrics["simulation_steps"] == 50
    t = np.load(run.attached["trace"])["t"]
    assert abs(t[-1] - 0.5) < 1e-9


def test_trace_interval_never_finer_than_timestep(tmp_path):
    run, _ = _sim(tmp_path, scenario={"duration_s": 0.2, "trace_interval_s": 1e-9})
    assert len(np.load(run.attached["trace"])["t"]) <= 21


def test_divergence_stops_the_run_with_a_clear_error(tmp_path):
    def blow_up(model, data, state, run):
        data.qpos[0] = np.nan
    with pytest.raises(RuntimeError, match="diverged"):
        _sim(tmp_path, scenario={"duration_s": 5}, before_step=blow_up)


def _exec(tmp_path, code, n=3):
    from kernel.execution import Evaluation, execute
    (tmp_path / "experiment.md").write_text("x")
    sim = tmp_path / "simulation.py"
    sim.write_text(code)
    evals = [Evaluation({}, {}, i) for i in range(n)]
    return execute(sim, tmp_path, evals)


def test_broken_module_fails_once_not_per_run(tmp_path):
    counter = tmp_path / "count.txt"
    recs = _exec(tmp_path, f"open({str(counter)!r}, 'a').write('x')\nraise ImportError('nope')\n")
    assert len(recs) == 1 and "could not be loaded" in recs[0].error
    assert counter.read_text() == "x"          # module body ran exactly once


def test_sys_exit_in_evaluate_becomes_a_failed_record(tmp_path):
    recs = _exec(tmp_path, "import sys\ndef evaluate(c, s, seed, run):\n    sys.exit(3)\n")
    assert len(recs) == 3 and all(r.status.value == "failed" and "SystemExit" in r.error for r in recs)
