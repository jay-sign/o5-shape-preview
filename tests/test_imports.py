"""Every application module imports on a bare install (optional packages must not break a whole package)."""
import importlib
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKIP_DIRS = {
    "libs", "tests", "projects", "demos", "node_modules", "out", "scripts",
    "gen", "generators", "__pycache__", "docs", "resources", "dist", "build",
    "backend-bundle", "sandbox", "scratch",
}


def _modules():
    for root, dirs, files in os.walk(ROOT):
        dirs[:] = sorted(d for d in dirs if d not in SKIP_DIRS and not d.startswith("."))
        for fname in sorted(files):
            if not fname.endswith(".py") or fname == "__main__.py":
                continue
            rel = Path(root, fname).relative_to(ROOT)
            yield ".".join(rel.with_suffix("").parts).removesuffix(".__init__")


def test_every_module_imports():
    failed = []
    for name in _modules():
        try:
            importlib.import_module(name)
        except BaseException as exc:  # noqa: BLE001 - report all of them at once
            failed.append(f"{name}: {type(exc).__name__}: {str(exc)[:100]}")
    assert not failed, "\n".join(failed)
