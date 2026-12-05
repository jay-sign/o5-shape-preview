"""Shared plumbing: the agent-library import (with an offline stand-in), and a sandboxed Workspace. Design tokens live in design.py."""
from __future__ import annotations
import json, math, os, re
from pathlib import Path

try:
    from ai import ToolCollection, ToolResponse
    HAVE_AI = True

    # Enhance ai.ToolCollection with funcs, list, and get for o5_studio compatibility
    if not hasattr(ToolCollection, "funcs"):
        @property
        def _get_funcs(self):
            return {fn.__name__: fn for fn, _ in self._tools}
        ToolCollection.funcs = _get_funcs

    if not hasattr(ToolCollection, "list"):
        def _tc_list(self):
            return sorted(self.funcs)
        ToolCollection.list = _tc_list

    if not hasattr(ToolCollection, "get"):
        def _tc_get(self, name):
            return self.funcs[name]
        ToolCollection.get = _tc_get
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

        def __add__(self, other):
            c = ToolCollection()
            c.funcs.update(self.funcs)
            if hasattr(other, "funcs"):
                c.funcs.update(other.funcs)
            return c

        def list(self):
            return sorted(self.funcs)

        def get(self, name):
            return self.funcs[name]


class Workspace:
    """All tools read and write inside one root directory; anything that resolves outside it is refused.
    When root is None, it dynamically resolves against active tools.tool_scope."""

    def __init__(self, root=None):
        self._explicit_root = Path(root).resolve() if root is not None else None
        if self._explicit_root is not None:
            self._explicit_root.mkdir(parents=True, exist_ok=True)

    @property
    def root(self) -> Path:
        if self._explicit_root is not None:
            return self._explicit_root
        try:
            from tools.tool_scope import tool_scope
            return tool_scope.root
        except Exception:
            return Path.cwd().resolve()

    def safe(self, rel: str) -> Path:
        if not isinstance(rel, str) or not rel.strip():
            raise ValueError("path must be a non-empty string")
        norm = rel.strip().replace("\\", "/")
        if self._explicit_root is None:
            try:
                from tools.tool_scope import tool_scope
                exp = tool_scope.experiment
                proj = tool_scope.project
                temp_dir = tool_scope.temp_dir
            except Exception:
                exp = None
                proj = None
                temp_dir = None
            if exp is not None:
                try:
                    from tools.fs_policy import FsPolicy, PolicyError
                    return FsPolicy.for_experiment(exp, proj).resolve_write(norm)
                except PolicyError as e:
                    raise ValueError(str(e)) from e
            if temp_dir is not None and (
                norm in ("temp", "scratch")
                or norm.startswith(("temp/", "scratch/"))
            ):
                tail = norm.split("/", 1)[1] if "/" in norm else "."
                troot = temp_dir.resolve()
                tp = (troot / tail).resolve()
                try:
                    tp.relative_to(troot)
                except ValueError as e:
                    raise ValueError("path must stay inside the workspace") from e
                return tp
        root = self.root
        p = (root / rel).resolve()
        try:
            p.relative_to(root)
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
        if p.suffix.lower() != suffix.lower():
            raise ValueError(f"output path must end with {suffix}")
        if self._explicit_root is None:
            try:
                from tools.tool_scope import tool_scope
                tool_scope._check_write_target(p, rel)  # not the pinned world, not project files
            except ImportError:
                pass
        p.parent.mkdir(parents=True, exist_ok=True)
        return p

    def rel(self, p) -> str:
        resolved = Path(p).resolve()
        if self._explicit_root is None:
            try:
                from tools.tool_scope import tool_scope
                if tool_scope.temp_dir is not None:
                    troot = tool_scope.temp_dir.resolve()
                    try:
                        sub = resolved.relative_to(troot)
                        return f"temp/{sub.as_posix()}" if sub.as_posix() != "." else "temp"
                    except ValueError:
                        pass
            except Exception:
                pass
        return str(resolved.relative_to(self.root))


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
