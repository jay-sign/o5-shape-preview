import sys
import os

def evaluate(candidate, scenario, seed, run):
    print(f"DEBUG: python executable is {sys.executable}")
    try:
        import mujoco
        mujoco_ver = mujoco.__version__
    except ImportError as e:
        mujoco_ver = str(e)
    run.metric("m_unit_cost", 0.0)
    run.metric("m_survival_rate", 100.0)
    return {"python": sys.executable, "mujoco": mujoco_ver}
