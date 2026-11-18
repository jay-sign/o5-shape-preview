"""The experiment contract (experiment.md) is written once by the Designer and then frozen.

* ``ensure_valid`` checks the contract with the same validator the Designer is told to use, gives the
  Designer one repair round if it is invalid, and fails clearly otherwise (no Worker runs on a broken plan).
* ``freeze`` makes the file read-only and keeps a copy in app data; ``restore_if_changed`` puts the copy back
  if anything (a shell command, a stray edit) altered it, so the Reviewer always judges against the real contract.
"""
from __future__ import annotations

import os
import stat
from pathlib import Path
from typing import Callable

from tools.experiment_design.validator import validate_plan_file

FROZEN_NAME = "experiment.frozen.md"


def _frozen_copy(experiment) -> Path:
    base = Path(experiment.backups_dir)
    base.mkdir(parents=True, exist_ok=True)
    return base / FROZEN_NAME


def _set_mode(path: Path, writable: bool) -> None:
    try:
        path.chmod(stat.S_IRUSR | stat.S_IRGRP | stat.S_IROTH | (stat.S_IWUSR if writable else 0))
    except OSError:
        pass


def unfreeze(experiment) -> None:
    path = Path(experiment.design_path)
    if path.is_file():
        _set_mode(path, True)


def freeze(experiment, refresh: bool = False) -> None:
    path = Path(experiment.design_path)
    if not path.is_file():
        return
    copy = _frozen_copy(experiment)
    if refresh or not copy.is_file():
        copy.write_text(path.read_text(encoding="utf-8"), encoding="utf-8")
    _set_mode(path, False)


def restore_if_changed(experiment, warn: Callable[[str], None] | None = None) -> bool:
    """Put the frozen contract back if it was altered or deleted. Returns True if a restore happened."""
    path, copy = Path(experiment.design_path), _frozen_copy(experiment)
    if not copy.is_file():
        return False
    original = copy.read_text(encoding="utf-8")
    try:
        current = path.read_text(encoding="utf-8") if path.is_file() else None
    except OSError:
        current = None
    if current == original:
        return False
    if path.is_file():
        _set_mode(path, True)
    path.write_text(original, encoding="utf-8")
    _set_mode(path, False)
    if warn:
        warn("experiment.md was changed after the Designer froze it; the original contract was restored.")
    return True


def ensure_valid(experiment, repair: Callable[[str], None]) -> list[str]:
    """Validate the contract; on failure call ``repair(prompt)`` once and re-check. Raises RuntimeError if still invalid."""
    path = Path(experiment.design_path)
    ok, diagnostics = validate_plan_file(str(path))
    if ok:
        return []
    repair(
        f"The experiment contract at `{path.name}` failed validation. Read it, fix every issue below, "
        "call validate_experiment_design until it returns valid=true, and stop.\n\n"
        + "\n".join(f"- {d}" for d in diagnostics)
    )
    ok, diagnostics = validate_plan_file(str(path))
    if not ok:
        raise RuntimeError("The experiment contract is invalid and could not be repaired:\n" + "\n".join(diagnostics[:15]))
    return diagnostics
