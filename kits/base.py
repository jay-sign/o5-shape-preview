"""A kit is a domain in a box: references, typed tools, a short playbook, a cheap quality check and one fast loop.

Every kit lives in ``kits/<name>/`` with ``PLAYBOOK.md`` (one page: choose a reference, adapt it, draft, look, polish once,
final render) and an optional ``references/`` folder of bundled assets. The user's own assets in the project's
``references/`` folder are offered alongside the bundled ones, so a kit works with what the user brings and with what it ships.
"""
from __future__ import annotations

import json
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
        for source, base in (("project", getattr(project, "references_dir", None)), ("kit", self.root / "references")):
            if base and Path(base).is_dir():
                for f in sorted(Path(base).rglob("*")):
                    if f.is_file() and not f.name.startswith("."):
                        out.append({"name": f.stem, "path": str(f), "source": source})
        return out

    def preset(self, project: Any, kind: str, use_bundled: bool = True) -> tuple[dict, str]:
        """The ``<kind>.json`` reference as ``(data, note)``: the user's own file in the project's ``references/`` wins over the
        one the kit ships. ``use_bundled=False`` looks only at the user's file (for presets the kit merges itself). A user file that cannot be read is skipped with a ``note`` saying why; ``({}, "")`` means no preset."""
        note = ""
        sources = (("project", getattr(project, "references_dir", None)),) + ((("kit", self.root / "references"),) if use_bundled else ())
        for source, base in sources:
            f = Path(base) / f"{kind}.json" if base else None
            if f and f.is_file():
                try:
                    data = json.loads(f.read_text(encoding="utf-8"))
                    if isinstance(data, dict):
                        return data, note
                    raise ValueError("expected a JSON object")
                except (OSError, ValueError) as exc:
                    note = f"{f.name} in {source} references was not used: {exc}"
        return {}, note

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
