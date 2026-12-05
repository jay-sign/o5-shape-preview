"""A composable MuJoCo component for generated experiment programs.

An experiment calls :func:`simulate` from its own general ``evaluate``
function. MuJoCo is therefore one component in an evaluator pipeline, never
the identity of the whole experiment.
"""
from __future__ import annotations

from pathlib import Path
import shutil
from typing import Any, Callable

from .run import Run


def _resolve_world_path(experiment_dir: Path, explicit: str | Path | None) -> tuple[Path, Path | None]:
    composed_dir: Path | None = None
    if explicit is not None:
        path = Path(explicit).expanduser().resolve()
    else:
        # Standard visible location: <project>/experiments/<experiment-id>/.
        try:
            from .world_bundle import world_xml as _pinned
            path = _pinned(experiment_dir, experiment_dir.parents[1])
            if path is None:
                raise ValueError("this project has no world yet")
            from .world_overlay import compose, overlay_files
            if overlay_files(experiment_dir / "overlays"):
                from tools.scratch import make_scratch
                composed_dir = make_scratch("world_composed_")
                path = compose(path, experiment_dir / "overlays", composed_dir / "world.xml")
        except IndexError as exc:
            raise ValueError("world_xml_path is required outside a normal project experiment directory") from exc
    if not path.is_file():
        if composed_dir is not None:
            shutil.rmtree(composed_dir, ignore_errors=True)
        raise FileNotFoundError(f"MuJoCo world does not exist: {path}")
    return path, composed_dir


def _world_path(experiment_dir: Path, explicit: str | Path | None) -> Path:
    return _resolve_world_path(experiment_dir, explicit)[0]


def _number(value: Any, name: str, default: float) -> float:
    if value is None:
        return default
    if not isinstance(value, (int, float)) or isinstance(value, bool) or value <= 0:
        raise ValueError(f"{name} must be a positive number")
    return float(value)


def simulate(
    candidate: dict[str, Any],
    scenario: dict[str, Any],
    seed: int,
    run: Run,
    *,
    build: Callable[[Any, dict[str, Any], dict[str, Any], Any], Any],
    setup: Callable[[Any, Any, dict[str, Any], dict[str, Any], Any, Run], Any] | None = None,
    before_step: Callable[[Any, Any, Any, Run], Any] | None = None,
    after_step: Callable[[Any, Any, Any, Run], Any] | None = None,
    finished: Callable[[Any, Any, Any, Run], bool] | None = None,
    measure: Callable[[Any, Any, Any, Run], dict[str, Any] | None] | None = None,
    world_xml_path: str | Path | None = None,
    duration_s: float | None = None,
    trace_interval_s: float | None = None,
) -> dict[str, Any] | None:
    """Run one MuJoCo component evaluation and attach a replay trace.

    ``build`` adds the experiment overlay to a fresh immutable base world.
    ``before_step`` runs before each physics step, so it is the right place to
    set actuator controls. ``after_step`` observes the resulting state.
    ``measure`` returns the component's final metric values.

    The scenario may provide ``duration_s`` and ``trace_interval_s``. Explicit
    function arguments take priority. Defaults are 5 seconds and 1/60 second.
    """
    try:
        import mujoco
        import numpy as np
    except ModuleNotFoundError as exc:
        raise RuntimeError("MuJoCo evaluations require the optional mujoco and numpy dependencies") from exc

    if not callable(build):
        raise TypeError("MuJoCo build must be callable")
    world, composed_dir = _resolve_world_path(run.experiment_dir, world_xml_path or run.world_xml_path)
    try:
        spec = mujoco.MjSpec.from_file(str(world))
        rng = np.random.default_rng(seed)
        build(spec, candidate, scenario, rng)
        model = spec.compile()
        data = mujoco.MjData(model)
        state = setup(model, data, candidate, scenario, rng, run) if setup else None

        requested_duration = duration_s if duration_s is not None else scenario.get("duration_s")
        simulation_duration = _number(requested_duration, "duration_s", 5.0)
        requested_interval = trace_interval_s if trace_interval_s is not None else scenario.get("trace_interval_s")
        trace_interval = _number(
            requested_interval,
            "trace_interval_s",
            1 / 60,
        )
        # Never sample faster than the physics steps: a 1e-9 s interval would store a frame per step for nothing.
        trace_interval = max(trace_interval, float(model.opt.timestep))
        times: list[float] = []
        qpos: list[Any] = []
        qvel: list[Any] = []
        next_trace_time = 0.0
        steps = 0
        diverged = False

        def record() -> None:
            times.append(float(data.time))
            qpos.append(data.qpos.copy())
            qvel.append(data.qvel.copy())

        blowup = [mujoco.mjtWarning.mjWARN_BADQPOS, mujoco.mjtWarning.mjWARN_BADQVEL, mujoco.mjtWarning.mjWARN_BADQACC]
        max_steps = int(simulation_duration / float(model.opt.timestep)) + 2    # time can never legitimately take longer
        last_time = 0.0
        while data.time < simulation_duration:
            if before_step:
                before_step(model, data, state, run)
            mujoco.mj_step(model, data)
            steps += 1
            # MuJoCo does not leave NaNs behind: on a blow-up it raises a warning and RESETS the data (time back to
            # zero), which would make this loop run forever. Detect that, or a non-finite state, or a runaway loop.
            if (any(data.warning[w].number for w in blowup) or data.time < last_time or steps > max_steps
                    or not (np.isfinite(data.qpos).all() and np.isfinite(data.qvel).all())):
                diverged = True
                break
            last_time = data.time
            if after_step:
                after_step(model, data, state, run)
            if data.time >= next_trace_time:
                record()
                next_trace_time += trace_interval
            if finished and finished(model, data, state, run):
                break
        if not diverged and (not times or times[-1] < float(data.time)):
            record()                                    # the replay should end on the final state

        data_dir = run.experiment_dir / "artifacts" / "data"
        data_dir.mkdir(parents=True, exist_ok=True)
        trace_path = data_dir / f"{run.run_id}_trace.npz"
        np.savez_compressed(trace_path, t=np.asarray(times), qpos=np.asarray(qpos), qvel=np.asarray(qvel))
        run.attach("trace", trace_path)
        run.metric("simulation_duration_s", float(data.time))
        run.metric("simulation_steps", steps)
        if diverged:
            # Measuring a NaN state would only produce a confusing "NaN metric" error, so say what happened.
            run.metric("simulation_diverged", True)
            raise RuntimeError(
                f"The physics diverged (non-finite state) at t={data.time:.4f}s after {steps} steps. Check masses, "
                "contact parameters, the timestep and any applied forces or controls. The partial trace was saved.")

        result = measure(model, data, state, run) if measure else None
        if result is not None and not isinstance(result, dict):
            raise TypeError("simulation.py measure() must return a dictionary of final metrics or None")
        return result
    finally:
        if composed_dir is not None:
            shutil.rmtree(composed_dir, ignore_errors=True)


__all__ = ["simulate"]
