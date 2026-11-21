"""A kit is a domain in a box: references, typed tools, a short playbook, a cheap quality check and one fast loop.

Every kit lives in ``kits/<name>/`` with ``PLAYBOOK.md`` (one page: choose a reference, adapt it, draft, look, polish once,
final render) and an optional ``references/`` folder of bundled assets. The user's own assets in the project's
``references/`` folder are offered alongside the bundled ones, so a kit works with what the user brings and with what it ships.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable

KITS_DIR = Path(__file__).parent


@dataclass
class Kit:
    name: str
    title: str
    check: Callable[[dict], dict] | None = None
    tags: tuple[str, ...] = ()
    root: Path = field(init=False)

    def __post_init__(self):
        self.root = KITS_DIR / self.name

    def playbook(self) -> str:
        p = self.root / "PLAYBOOK.md"
        return p.read_text(encoding="utf-8") if p.is_file() else ""

    def references(self, project: Any = None) -> list[dict]:
        """Bundled references plus the user's, as ``{name, path, source}``."""
        out = []
        for source, base in (("kit", self.root / "references"), ("project", getattr(project, "references_dir", None))):
            if base and Path(base).is_dir():
                for f in sorted(Path(base).rglob("*")):
                    if f.is_file() and not f.name.startswith("."):
                        out.append({"name": f.stem, "path": str(f), "source": source})
        return out

    def run_check(self, result: dict) -> dict:
        """Cheap quality check on a result: ``{ok, issues, notes}``. Kits without a check always pass."""
        if self.check is None:
            return {"ok": True, "issues": [], "notes": []}
        return self.check(result)


_KITS: dict[str, Kit] = {}


def register(kit: Kit) -> Kit:
    _KITS[kit.name] = kit
    return kit


def get(name: str) -> Kit | None:
    return _KITS.get(name)


def all_kits() -> list[Kit]:
    return list(_KITS.values())
