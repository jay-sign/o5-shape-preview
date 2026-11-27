"""Shared plumbing: the agent-library import (with an offline stand-in), a sandboxed Workspace, . Design tokens live in design.py."""
from __future__ import annotations
import json, math, os, re
from pathlib import Path

try:
    from ai import ToolCollection, ToolResponse
    HAVE_AI = True
except Exception:                                   # offline stand-in with the same surface the guide describes
    HAVE_AI = False

    class ToolResponse:
        def __init__(self, output, files=None):
            self.output, self.files = output, list(files or [])

    class ToolCollection:
        def __init__(self):
            self.funcs = {}

        def __call__(self, fn):
            self.funcs[fn.__name__] = fn
            return fn

        def list(self):
            return sorted(self.funcs)

        def get(self, name):
            return self.funcs[name]


class Workspace:
    """All tools read and write inside one root directory; anything that resolves outside it is refused."""

    def __init__(self, root):
        self.root = Path(root).resolve(); self.root.mkdir(parents=True, exist_ok=True)

    def safe(self, rel: str) -> Path:
        if not isinstance(rel, str) or not rel.strip():
            raise ValueError("path must be a non-empty string")
        p = (self.root / rel).resolve()
        try:
            p.relative_to(self.root)
        except ValueError as e:
            raise ValueError("path must stay inside the workspace") from e
        return p

    def existing(self, rel: str) -> Path:
        """Resolve an existing file in the workspace, checking ``artifacts/<rel>`` for bare deliverable names."""
        p = self.safe(rel)
        if p.exists():
            return p
        clean = str(rel).strip().replace("\\", "/").lstrip("./")
        if clean and not clean.startswith(("artifacts/", "temp/", "scratch/")):
            try:
                alt = self.safe(f"artifacts/{clean}")
                if alt.exists():
                    return alt
            except ValueError:
                pass
        return p

    def out(self, rel: str, suffix: str) -> Path:
        p = self.safe(rel)
        if p.suffix.lower() != suffix:
            raise ValueError(f"output path must end with {suffix}")
        p.parent.mkdir(parents=True, exist_ok=True)
        return p

    def rel(self, p) -> str:
        return str(Path(p).resolve().relative_to(self.root))


def err(code: str, message: str = "", **kw) -> dict:
    return dict(ok=False, error=code, message=message, **kw)


def parse_json(text: str, what: str):
    try:
        return json.loads(text), None
    except Exception as e:
        return None, err("bad_json", f"{what} is not valid JSON: {str(e)[:160]}")


def finite(x) -> bool:
    return isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x)


def hex_rgb(h: str):
    h = h.lstrip("#"); return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def luminance(rgb) -> float:
    def f(c):
        c /= 255; return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4
    r, g, b = rgb; return 0.2126 * f(r) + 0.7152 * f(g) + 0.0722 * f(b)


def contrast(a, b) -> float:
    la, lb = sorted((luminance(a), luminance(b)), reverse=True); return (la + 0.05) / (lb + 0.05)
