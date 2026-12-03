"""Every application module imports on a bare install (optional packages must not break a whole package)."""
import importlib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKIP_DIRS = {"libs", "tests", "projects", "node_modules", "out", "scripts", "gen", "generators", "__pycache__", "docs", "resources", "dist", "build", "backend-bundle", "sandbox", "scratch"}


def _modules():
    for path in ROOT.rglob("*.py"):
        rel = path.relative_to(ROOT)
        if any(part in SKIP_DIRS or part.startswith(".") for part in rel.parts) or path.name == "__main__.py":
            continue
        yield ".".join(rel.with_suffix("").parts).removesuffix(".__init__")


def test_every_module_imports():
    failed = []
    for name in _modules():
        try:
            importlib.import_module(name)
        except BaseException as exc:  # noqa: BLE001 - report all of them at once
            failed.append(f"{name}: {type(exc).__name__}: {str(exc)[:100]}")
    assert not failed, "\n".join(failed)
