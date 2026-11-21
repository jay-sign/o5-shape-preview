"""Make the libraries in ``libs/`` importable.

``libs/`` holds the engines the app works with: ``agentic_rl``, ``urbansim_toolkit`` (imported as
``urbansim``), ``petrilab`` and ``o5_toolkit_v3`` (imported as ``o5_toolkit``). ``ensure()`` puts
their folders on ``sys.path`` and on ``PYTHONPATH``, so this process and every script or workflow
it starts import them the same way.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

LIBS_DIR = Path(__file__).resolve().parent / "libs"
LIB_FOLDERS = ("agentic_rl", "urbansim_toolkit", "petrilab", "o5_toolkit_v3")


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
