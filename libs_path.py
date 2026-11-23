"""Make the libraries in ``libs/`` importable.

``libs/`` holds the engines the app works with: ``agentforge``, ``cityflow`` (imported as
``cityflow``), ``evolab`` and ``o5_studio`` (imported as ``o5_studio``). ``ensure()`` puts
their folders on ``sys.path`` and on ``PYTHONPATH``, so this process and every script or workflow
it starts import them the same way.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

LIBS_DIR = Path(__file__).resolve().parent / "libs"
LIB_FOLDERS = ("agentforge", "cityflow", "evolab", "o5_studio")


def lib_paths() -> list[str]:
    return [str(LIBS_DIR / name) for name in LIB_FOLDERS if (LIBS_DIR / name).is_dir()]


def ensure() -> list[str]:
    paths = lib_paths()
    for p in paths:
        if p not in sys.path:
            sys.path.append(p)
    current = [x for x in os.environ.get("PYTHONPATH", "").split(os.pathsep) if x]
    merged = current + [p for p in paths if p not in current]
    os.environ["PYTHONPATH"] = os.pathsep.join(merged)
    return paths


ensure()


def ensure_gl_backend() -> str | None:
    """Pick an off-screen OpenGL backend for MuJoCo when the machine has no display (servers, CI, containers).

    MuJoCo reads ``MUJOCO_GL`` when it is first imported, so this runs from ``kernel`` before any simulation module.
    A value the user set is never changed, and Windows and macOS (which always have a window system) are left alone.
    """
    if os.environ.get("MUJOCO_GL") or not sys.platform.startswith("linux"):
        return os.environ.get("MUJOCO_GL")
    if os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY"):
        return None
    os.environ["MUJOCO_GL"] = "egl"
    return "egl"


ensure_gl_backend()
