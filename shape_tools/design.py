"""The design loop: gives sub-agents generators/tools and iterates on preview renders.

Provides 4 main entry points:
- design(kind, description, ...): geometry tuning (rock, tree, building, terrain, cloud, city)
- design_material(description, ...): surface/shader swatch tuning
- design_lighting(description, ...): sun/sky lighting setup
- review_scene(script, ...): scene review with multi-angle renders
"""

from __future__ import annotations

import json
import re
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from . import child, lighting, registry, runner, surfaces

# Ensure repo root is on sys.path for ai imports
if str(registry.REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(registry.REPO_ROOT))

from ai import AgentCancelled, ToolResponse  # noqa: E402

# ---------------------------------------------------------------------------
# Constants & Defaults
# ---------------------------------------------------------------------------

DEFAULT_ITERATIONS = 3

SEED_KEY: dict[str, str | None] = {
    "rock": "seed",
    "tree_stylized": "branches.seed",
    "tree_albero": "branch_seed",
    "building": None,
    "terrain": "seed",
    "cloud": None,
    "city": "seed",
}

SURFACE_OK: frozenset[str] = frozenset({"rock", "terrain"})
VIEWS: tuple[str, ...] = ("perspective", "ground")
VIEW_NAMES: tuple[str, ...] = ("perspective", "ground", "topdown")
_SCENE_KINDS: tuple[str, ...] = tuple(registry.KINDS)

SEEING = """\
YOU CAN SEE YOUR OWN RENDERS.
Every successful build attempt comes back with its perspective render attached to
this conversation as an image. You are looking at it already.
"""

RESULT_BLOCK = """\
FINISH BY EMITTING THIS, AND NOTHING AFTER IT:

```json
{
  "params": {"seed": 3, "size": 1.6},
  "surface": "stone",
  "reads_as": "one sentence on what the render actually shows",
  "size_check": "asked for 0.6 m across, measured 0.61 m",
  "notes": "anything the caller should know",
  "confidence": "high"
}
```
"""

MATERIAL_RESULT_BLOCK = """\
FINISH BY EMITTING THIS, AND NOTHING AFTER IT:

```json
{
  "base": "plaster",
  "overrides": {"base_color": [0.86, 0.82, 0.74, 1.0], "roughness": 0.66},
  "reads_as": "one sentence on what the swatch actually shows",
  "notes": "anything the caller should know",
  "confidence": "high"
}
```
"""

LIGHTING_RESULT_BLOCK = """\
FINISH BY EMITTING THIS, AND NOTHING AFTER IT:

```json
{
  "preset": "afternoon",
  "overrides": {"elevation": 28.0, "sun_energy": 4.5},
  "reads_as": "one sentence on what the render actually shows",
  "shadow_check": "pole shadow falls to the right, about twice its height",
  "notes": "anything the caller should know",
  "confidence": "high"
}
```
"""

REVIEW_RESULT_BLOCK = """\
FINISH BY EMITTING THIS, AND NOTHING AFTER IT.

If the scene is structurally sound and matches the design intent:
```json
{
  "verdict": "looks_good",
  "reads_as": "one sentence on what the render actually shows",
  "findings": [],
  "confidence": "high"
}
```

If the scene has clear, visible problems:
```json
{
  "verdict": "needs_work",
  "reads_as": "one sentence on what the render actually shows",
  "findings": [
    {"severity": "high", "what": "the far tower floats about 2 m above the ground",
     "where": "Tower_03, right of frame", "fix": "set its z to 0"}
  ],
  "confidence": "high"
}
```

Use "looks_good" when the scene is structurally correct and reasonably matches
the design, even if minor polish could theoretically improve it. An empty
findings list from a reviewer who clearly looked is a useful and valid result.
Do not invent low-severity findings to seem thorough.
"""

# ---------------------------------------------------------------------------
# Binding State
# ---------------------------------------------------------------------------


@dataclass
class Binding:
    agent: Any
    project_dir: Path
    out_root: Path
    iterations: int = DEFAULT_ITERATIONS
    verbose: bool = True
    on_attempt: Any | None = None
    has_guidance: Any | None = None
    counts: dict[str, int] = field(default_factory=dict)

    def next_dir(self, kind: str) -> Path:
        self.counts[kind] = self.counts.get(kind, 0) + 1
        path = self.out_root / f"{kind}_{self.counts[kind]:02d}"
        path.mkdir(parents=True, exist_ok=True)
        return path


_BOUND: Binding | None = None


def bind(
    agent,
    *,
    project_dir: str | Path | None = None,
    out_dir: str | Path | None = None,
    iterations: int = DEFAULT_ITERATIONS,
    verbose: bool = True,
    on_attempt: Any | None = None,
    has_guidance: Any | None = None,
) -> Binding:
    """Point design tools at a parent agent and working directory."""
    global _BOUND
    root = Path(project_dir) if project_dir else registry.EXP_ROOT
    _BOUND = Binding(
        agent=agent,
        project_dir=root,
        out_root=Path(out_dir) if out_dir else root / "design",
        iterations=iterations,
        verbose=verbose,
        on_attempt=on_attempt,
        has_guidance=has_guidance,
    )
    _BOUND.out_root.mkdir(parents=True, exist_ok=True)
    return _BOUND


def binding() -> Binding:
    if _BOUND is None:
        raise RuntimeError("shape_tools is not bound. Call agent_tools.bind(coder, project_dir=...) first.")
    return _BOUND


# ---------------------------------------------------------------------------
# Attempt & Unified Session
# ---------------------------------------------------------------------------


def _canonical(value: Any) -> Any:
    """Normalise parameter dicts so int 1 and float 1.0 compare equal."""
    if isinstance(value, bool):
        return value
    if isinstance(value, int):
        return float(value)
    if isinstance(value, (list, tuple)):
        return [_canonical(v) for v in value]
    if isinstance(value, dict):
        return {k: _canonical(v) for k, v in value.items()}
    return value


_INFRA_MARKERS = ("ModuleNotFoundError", "ImportError", "SyntaxError", "IndentationError", "Interpreter not found")


@dataclass
class Attempt:
    params: dict[str, Any]
    surface: str | None
    variants: int
    ok: bool
    data: dict[str, Any] = field(default_factory=dict)
    error: str = ""
    seconds: float = 0.0
    previews: list[str] = field(default_factory=list)

    def key(self) -> str:
        return json.dumps(
            {"p": _canonical(self.params), "s": self.surface, "v": self.variants},
            sort_keys=True,
            default=str,
        )


def _is_cancelled(agent=None) -> bool:
    if runner.is_cancelled():
        return True
    if agent and getattr(agent, "_cancel_event", None) and agent._cancel_event.is_set():
        return True
    b = _BOUND
    if b and getattr(b.agent, "_cancel_event", None) and b.agent._cancel_event.is_set():
        return True
    return False


def _has_pending_guidance() -> bool:
    b = _BOUND
    fn = getattr(b, "has_guidance", None) if b is not None else None
    if callable(fn):
        try:
            return bool(fn())
        except Exception:
            return False
    return False


class DesignSession:
    """Unified session managing attempts, budget, and subprocess calls."""

    def __init__(self, kind: str, budget: int = DEFAULT_ITERATIONS, variants: int = 1):
        self.kind = kind
        self.budget = max(1, int(budget))
        self.variants = max(1, int(variants))
        self.out_dir = binding().next_dir(kind)
        self.attempts: list[Attempt] = []
        self.notes: list[str] = []
        self.infra_errors: list[str] = []

    @property
    def spent(self) -> int:
        return len(self.attempts)

    @property
    def left(self) -> int:
        return max(0, self.budget - self.spent)

    def find(self, attempt: Attempt) -> Attempt | None:
        k = attempt.key()
        return next((a for a in self.attempts if a.key() == k), None)

    def best(self) -> Attempt | None:
        return next((a for a in reversed(self.attempts) if a.ok), self.attempts[-1] if self.attempts else None)

    def chosen(self, claim: dict | None, params_key: str = "params") -> Attempt | None:
        """The attempt the specialist actually named in its result block, else the latest good one.

        The specialist may settle on an earlier attempt than the last one it tried; returning the last would
        hand the caller parameters the specialist did not pick.
        """
        claimed = (claim or {}).get(params_key)
        if isinstance(claimed, dict):
            want = _canonical(claimed)
            surface = (claim or {}).get("surface") or (claim or {}).get("base") or (claim or {}).get("preset")
            for a in reversed(self.attempts):
                if a.ok and _canonical(a.params) == want and (not surface or a.surface in (None, "", surface)):
                    return a
        return self.best()

    def execute_bpy(
        self,
        source: str,
        params: dict[str, Any],
        *,
        surface: str | None = None,
        variants: int | None = None,
        kinds: tuple[str, ...] = (),
        timeout: float = 300.0,
    ) -> Attempt:
        """Run one attempt in an isolated Blender subprocess."""
        if _is_cancelled():
            raise AgentCancelled("Build was stopped by user")

        attempt = Attempt(
            params=dict(params),
            surface=surface,
            variants=self.variants if variants is None else max(1, int(variants)),
            ok=False,
        )

        previous = self.find(attempt)
        if previous is not None:
            return previous

        started = time.time()
        result = runner.run_bpy(
            source,
            cwd=binding().project_dir,
            kinds=kinds or (self.kind,),
            artifact_dir=self.out_dir,
            timeout=timeout,
        )
        attempt.seconds = round(time.time() - started, 2)

        data = result.get("data") or {}
        attempt.ok = bool(result.get("ok") and data)
        attempt.data = data
        attempt.previews = list(data.get("previews") or [])

        if not attempt.ok:
            attempt.error = result.get("error") or "No result block emitted; check log."
            attempt.data.setdefault("log", runner.clean_log(result.get("stdout", ""), limit=1200))
            if any(m in (attempt.error or "") for m in _INFRA_MARKERS) or attempt.seconds < 2.0:
                self.infra_errors.append(attempt.error)
                return attempt
        else:
            # Check for zero-volume collapsed mesh
            size = data.get("size")
            if data.get("vertices") and isinstance(size, (list, tuple)) and len(size) == 3:
                flat_axes = [i for i, ext in enumerate(size) if abs(float(ext)) < 1e-4]
                if len(flat_axes) >= 2:
                    attempt.ok = False
                    attempt.error = "Mesh collapsed to zero volume. Try changing the seed."

        self.attempts.append(attempt)
        cb = getattr(binding(), "on_attempt", None)
        if cb:
            try:
                cb(
                    kind=self.kind,
                    attempt=self.spent,
                    total=self.budget,
                    ok=attempt.ok,
                    seconds=attempt.seconds,
                    data=attempt.data,
                    error=attempt.error,
                )
            except Exception:
                pass
        return attempt


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def call_expr(kind: str, params: dict[str, Any], *, name: str | None = None) -> str:
    """Format the st.make(...) call."""
    kw: dict[str, Any] = {}
    dotted: dict[str, Any] = {}
    for key, value in params.items():
        (kw if key.isidentifier() else dotted)[key] = value

    args = [f"{kind!r}"]
    if name:
        args.append(f"name={name!r}")
    args += [f"{k}={v!r}" for k, v in kw.items()]
    if dotted:
        args.append(f"**{repr(dotted)}")
    return f"st.make({', '.join(args)})"


def material_expr(base: str, overrides: dict[str, Any]) -> str:
    """Format the st.material(...) call."""
    args = [f"{base!r}"] + [f"{k}={v!r}" for k, v in overrides.items()]
    return f"st.material({', '.join(args)})"


def load_prompt(name: str, **fields: str) -> str:
    """Load prompt file and format placeholders."""
    text = ""
    try:
        from prompts_data import get_prompt
        text = get_prompt(name) or ""
    except ImportError:
        pass

    if not text:
        candidates = []
        if _BOUND and getattr(_BOUND.agent, "prompts_dir", None):
            candidates.append(Path(_BOUND.agent.prompts_dir) / f"{name}.txt")
        candidates.append(registry.PROMPTS_DIR / f"{name}.txt")

        for path in candidates:
            if path.is_file():
                text = path.read_text(encoding="utf-8")
                break

    if not text:
        return ""
    for k, v in fields.items():
        text = text.replace("{" + k + "}", str(v))
    return text


_FENCE = re.compile(r"```(json)?[ \t]*\r?\n?(.*?)```", re.DOTALL | re.IGNORECASE)


def extract_last_json(text: str | None) -> Any:
    """Parse the last JSON code block from an agent message."""
    if not text or not text.strip():
        return None
    matches = _FENCE.findall(text)
    tagged = [body for tag, body in matches if tag]
    untagged = [body for tag, body in matches if not tag]
    for body in [*reversed(tagged), *reversed(untagged), text]:
        try:
            return json.loads(body.strip())
        except (json.JSONDecodeError, ValueError):
            continue
    return None


def _run_subagent_loop(
    agent, task: str, files: list[str | Path] | None = None, label: str = "", max_rounds: int = 12
) -> str:
    """Run a sub-agent to completion using streaming tool loop."""
    if _is_cancelled(agent):
        raise AgentCancelled("Build was stopped by user")

    def _safe_write(msg: str):
        try:
            sys.stdout.write(msg)
            sys.stdout.flush()
        except Exception:
            try:
                sys.stdout.buffer.write(msg.encode("utf-8", "replace"))
                sys.stdout.flush()
            except Exception:
                pass

    if binding().verbose:
        _safe_write(f"\033[90m  ┌ [{label}]\033[0m\n")

    response = agent.ask(task, files=files, stream=True)
    for chunk in response:
        if _is_cancelled(agent):
            raise AgentCancelled("Build was stopped by user")
        if binding().verbose and chunk.text:
            _safe_write(chunk.text)

    rounds = 0
    while response.has_tool_calls and rounds < max_rounds:
        if _is_cancelled(agent):
            raise AgentCancelled("Build was stopped by user")
        if _has_pending_guidance():
            break
        rounds += 1
        results = agent.tools.run_all(response.tool_calls)
        if _is_cancelled(agent):
            raise AgentCancelled("Build was stopped by user")
        if _has_pending_guidance():
            break
        response = agent.tools.respond(results, context=response)
        for chunk in response:
            if _is_cancelled(agent):
                raise AgentCancelled("Build was stopped by user")
            if binding().verbose and chunk.text:
                _safe_write(chunk.text)

    if binding().verbose:
        _safe_write(f"\n\033[90m  └ [{label}] done ({rounds} rounds)\033[0m\n")

    return response.text or ""


# ---------------------------------------------------------------------------
# 1. Geometry Designer
# ---------------------------------------------------------------------------


def design(kind: str, description: str, *, variants: int = 1, iterations: int | None = None) -> dict[str, Any]:
    """Have a specialist find parameters for `kind` matching `description`."""
    bound = binding()
    session = DesignSession(kind, budget=iterations or bound.iterations, variants=variants)
    spec = registry.spec(kind)

    # Specialist tools
    def read_generator_docs(name: str = "") -> str:
        try:
            from prompts_data import get_doc
            for doc_name in spec.docs:
                content = get_doc(doc_name)
                if content:
                    return f"# {Path(doc_name).name}\n\n{content[:12000]}"
        except ImportError:
            pass

        paths = spec.doc_paths()
        if not paths:
            return f"{kind} has no extra docs; brief is complete."
        p = paths[0]
        if not p.is_file():
            return f"{kind} has no extra docs; brief is complete."
        return f"# {p.name}\n\n{p.read_text(encoding='utf-8', errors='replace')[:12000]}"

    def try_params(params_json: str, surface: str = "") -> ToolResponse:
        if session.left <= 0:
            return ToolResponse(output={"ok": False, "error": "Budget spent. Emit result block now."})
        try:
            params = json.loads(params_json) if params_json.strip() else {}
        except Exception as e:
            return ToolResponse(output={"ok": False, "error": f"Invalid JSON: {e}"})
        if not isinstance(params, dict):
            return ToolResponse(output={"ok": False, "error": "params_json must be a JSON object of generator parameters."})

        source = child.geometry(
            kind=kind,
            params=params,
            out_dir=session.out_dir,
            prefix=f"try{session.spent + 1:02d}",
            variants=session.variants,
            seed_key=SEED_KEY.get(kind),
            surface=surface or None,
            views=VIEWS,
            name=kind,
        )
        timeout = spec.approx_seconds * session.variants * 4 + 180.0
        attempt = session.execute_bpy(source, params, surface=surface or None, timeout=timeout)

        if not attempt.ok:
            return ToolResponse(output={"ok": False, "error": attempt.error, "attempts_left": session.left})

        d = attempt.data
        report = {
            "ok": True,
            "attempt": f"{session.spent}/{session.budget}",
            "params": attempt.params,
            "size_xyz": d.get("size"),
            "sits_at_z": d.get("sits_at_z"),
            "vertices": d.get("vertices"),
            "polygons": d.get("polygons"),
            "attempts_left": session.left,
        }
        preview_img = attempt.previews[:1] if attempt.previews else []
        return ToolResponse(output=report, files=preview_img)

    # Setup specialist agent
    agent = bound.agent.copy(name=f"{kind}-designer")
    brief = load_prompt(
        f"generators/{kind}",
        catalogue=registry.describe(kind),
        surfaces=surfaces.describe_surfaces() if kind in SURFACE_OK else "(none)",
        seed_key=str(SEED_KEY.get(kind)),
        budget=str(session.budget),
        variants=str(session.variants),
        result_block=RESULT_BLOCK,
    ) or f"You are a {kind} specialist.\n{registry.describe(kind)}\n{RESULT_BLOCK}"

    agent.system_prompt = f"{SEEING}\n{brief}"
    agent.tools.add(read_generator_docs)
    agent.tools.add(try_params)

    task = f"Design a {kind} matching:\n{description.strip()}\nBudget: {session.budget} attempts. Call try_params."
    final_text = _run_subagent_loop(agent, task, label=f"{kind}-designer", max_rounds=session.budget * 2 + 4)

    claim = extract_last_json(final_text) or {}
    best = session.chosen(claim)
    if best is None or not best.ok:
        return {
            "ok": False,
            "kind": kind,
            "error": best.error if best else "No successful builds",
            "description": description,
        }

    params = best.params
    return {
        "ok": True,
        "kind": kind,
        "snippet": call_expr(kind, params),
        "params": params,
        "surface": best.surface,
        "reads_as": claim.get("reads_as", ""),
        "confidence": claim.get("confidence") or ("high" if claim else "unknown"),
        "measurements": best.data,
        "preview": best.previews[0] if best.previews else "",
        "previews": best.previews,
        "attempts": session.spent,
    }


# ---------------------------------------------------------------------------
# 2. Material Designer
# ---------------------------------------------------------------------------


def design_material(
    description: str, *, base: str = "", iterations: int | None = None, glb_safe: bool = True
) -> dict[str, Any]:
    """Have a specialist tune a PBR material on a rendered swatch."""
    bound = binding()
    session = DesignSession("material", budget=iterations or bound.iterations)

    def describe_surface(key: str) -> str:
        return surfaces.describe_surface(key) if key in surfaces.SURFACES else f"Unknown surface {key}."

    def try_surface(base_name: str, overrides_json: str = "{}") -> ToolResponse:
        if session.left <= 0:
            return ToolResponse(output={"ok": False, "error": "Budget spent. Emit result block now."})
        try:
            overrides = json.loads(overrides_json) if overrides_json.strip() else {}
        except Exception as e:
            return ToolResponse(output={"ok": False, "error": f"Invalid JSON: {e}"})
        if not isinstance(overrides, dict):
            return ToolResponse(output={"ok": False, "error": "overrides_json must be a JSON object."})

        source = child.material(
            base=base_name,
            overrides=overrides,
            out_dir=session.out_dir,
            prefix=f"try{session.spent + 1:02d}",
            glb_safe=glb_safe,
        )
        attempt = session.execute_bpy(source, overrides, surface=base_name, kinds=("building", "terrain"))
        if not attempt.ok:
            return ToolResponse(output={"ok": False, "error": attempt.error, "attempts_left": session.left})

        d = attempt.data
        report = {
            "ok": True,
            "attempt": f"{session.spent}/{session.budget}",
            "base": base_name,
            "overrides": overrides,
            "resolved": {"base_color": d.get("base_color"), "roughness": d.get("roughness")},
            "attempts_left": session.left,
        }
        return ToolResponse(output=report, files=attempt.previews[:1])

    agent = bound.agent.copy(name="material-designer")
    brief = load_prompt(
        "material",
        surfaces=surfaces.describe_surfaces(),
        tunable="\n".join(f"  {n}" for n in surfaces.TUNABLE),
        budget=str(session.budget),
        glb_safe=str(glb_safe),
        result_block=MATERIAL_RESULT_BLOCK,
    ) or f"Material Specialist:\n{surfaces.describe_surfaces()}\n{MATERIAL_RESULT_BLOCK}"

    agent.system_prompt = f"{SEEING}\n{brief}"
    agent.tools.add(describe_surface)
    agent.tools.add(try_surface)

    task = f"Design a material for:\n{description}\nBase: {base or 'pick closest'}\nCall try_surface."
    final_text = _run_subagent_loop(agent, task, label="material-designer", max_rounds=session.budget * 2 + 4)

    claim = extract_last_json(final_text) or {}
    best = session.chosen(claim, "overrides")
    if best is None or not best.ok:
        return {"ok": False, "error": best.error if best else "No successful swatches", "description": description}

    chosen_base = best.surface or (base or "plaster")
    return {
        "ok": True,
        "snippet": material_expr(chosen_base, best.params),
        "base": chosen_base,
        "overrides": best.params,
        "reads_as": claim.get("reads_as", ""),
        "confidence": claim.get("confidence") or ("high" if claim else "unknown"),
        "preview": best.previews[0] if best.previews else "",
        "attempts": session.spent,
    }


# ---------------------------------------------------------------------------
# 3. Lighting Designer
# ---------------------------------------------------------------------------


def design_lighting(
    description: str, *, script: str | Path | None = None, preset: str = "", iterations: int | None = None
) -> dict[str, Any]:
    """Have a specialist find a lighting setup that matches description."""
    bound = binding()
    session = DesignSession("lighting", budget=iterations or bound.iterations)

    def describe_light(key: str) -> str:
        return lighting.describe_light(key) if key in lighting.LIGHTING else f"Unknown preset {key}."

    def try_light(preset_name: str, overrides_json: str = "{}") -> ToolResponse:
        if session.left <= 0:
            return ToolResponse(output={"ok": False, "error": "Budget spent. Emit result block now."})
        try:
            overrides = json.loads(overrides_json) if overrides_json.strip() else {}
        except Exception as e:
            return ToolResponse(output={"ok": False, "error": f"Invalid JSON: {e}"})
        if not isinstance(overrides, dict):
            return ToolResponse(output={"ok": False, "error": "overrides_json must be a JSON object."})

        source = child.scene(
            out_dir=session.out_dir,
            prefix=f"try{session.spent + 1:02d}",
            script=str(script) if script else None,
            preset=preset_name,
            overrides=overrides,
            views=VIEWS,
        )
        attempt = session.execute_bpy(
            source, overrides, surface=preset_name, kinds=_SCENE_KINDS if script else ("building", "terrain")
        )
        if not attempt.ok:
            return ToolResponse(output={"ok": False, "error": attempt.error, "attempts_left": session.left})

        d = attempt.data
        report = {
            "ok": True,
            "attempt": f"{session.spent}/{session.budget}",
            "preset": preset_name,
            "lighting": d.get("lighting"),
            "attempts_left": session.left,
        }
        return ToolResponse(output=report, files=attempt.previews[:1])

    agent = bound.agent.copy(name="lighting-designer")
    brief = load_prompt(
        "lighting",
        lighting=lighting.describe_lighting(),
        tunable="\n".join(f"  {n}" for n in lighting.TUNABLE),
        budget=str(session.budget),
        subject="the scene" if script else "a stand-in composition",
        result_block=LIGHTING_RESULT_BLOCK,
    ) or f"Lighting Specialist:\n{lighting.describe_lighting()}\n{LIGHTING_RESULT_BLOCK}"

    agent.system_prompt = f"{SEEING}\n{brief}"
    agent.tools.add(describe_light)
    agent.tools.add(try_light)

    task = f"Design lighting for:\n{description}\nPreset: {preset or 'pick closest'}\nCall try_light."
    final_text = _run_subagent_loop(agent, task, label="lighting-designer", max_rounds=session.budget * 2 + 4)

    claim = extract_last_json(final_text) or {}
    best = session.chosen(claim, "overrides")
    if best is None or not best.ok:
        return {"ok": False, "error": best.error if best else "No successful lighting", "description": description}

    chosen_preset = best.surface or (preset or "noon")
    return {
        "ok": True,
        "snippet": lighting.light_expr(chosen_preset, best.params),
        "preset": chosen_preset,
        "overrides": best.params,
        "reads_as": claim.get("reads_as", ""),
        "confidence": claim.get("confidence") or ("high" if claim else "unknown"),
        "preview": best.previews[0] if best.previews else "",
        "attempts": session.spent,
    }


# ---------------------------------------------------------------------------
# 4. Scene Reviewer
# ---------------------------------------------------------------------------


def review_scene(
    script: str | Path, *, focus: str = "", looks: int = 3,
    review_number: int = 1, previous_findings: list[dict] | None = None,
) -> dict[str, Any]:
    """Render a finished scene and have a reviewer agent inspect findings."""
    bound = binding()
    path = Path(script)
    if not path.is_absolute():
        if (bound.project_dir / script).is_file():
            path = (bound.project_dir / script).resolve()
        elif (Path.cwd() / script).is_file():
            path = (Path.cwd() / script).resolve()
        else:
            path = path.resolve()
    else:
        path = path.resolve()

    if not path.is_file():
        return {"ok": False, "error": f"No such script: {script}"}

    session = DesignSession("review", budget=looks)

    def look(preset: str = "", views: str = "perspective,ground") -> ToolResponse:
        if session.left <= 0:
            return ToolResponse(output={"ok": False, "error": "Used all looks. Emit result block now."})
        wanted = tuple(v.strip() for v in views.split(",") if v.strip())
        source = child.scene(
            out_dir=session.out_dir,
            prefix=f"look{session.spent + 1:02d}",
            script=str(path),
            preset=preset or None,
            views=wanted,
            resolution=896,
            samples=48,
        )
        attempt = session.execute_bpy(source, {"views": list(wanted)}, surface=preset or None, kinds=_SCENE_KINDS)
        if not attempt.ok:
            return ToolResponse(output={"ok": False, "error": attempt.error, "looks_left": session.left})

        d = attempt.data
        report = {
            "ok": True,
            "look": f"{session.spent}/{session.budget}",
            "scene": d.get("scene"),
            "script_error": d.get("script_error"),
            "looks_left": session.left,
        }
        return ToolResponse(output=report, files=attempt.previews)

    agent = bound.agent.copy(name="scene-reviewer")
    brief = load_prompt(
        "review",
        lighting=lighting.describe_lighting(),
        views=", ".join(VIEW_NAMES),
        budget=str(session.budget),
        result_block=REVIEW_RESULT_BLOCK,
    ) or f"Scene Reviewer:\n{REVIEW_RESULT_BLOCK}"

    agent.system_prompt = f"{SEEING}\n{brief}"
    agent.tools.add(look)

    # Attach design doc if available as the source of truth
    design_files: list[str] = []
    for candidate in [path.parent / "design.md", bound.project_dir / "design.md", Path.cwd() / "design.md"]:
        if candidate.is_file():
            design_files.append(str(candidate))
            break

    # Build history context so the reviewer knows what was already reported
    history_block = ""
    if previous_findings:
        history_block = "\n\n## Previous Review History\n"
        for past in previous_findings:
            history_block += (
                f"\n### Review #{past['review']} — verdict: {past['verdict']}\n"
                f"Reads as: {past['reads_as']}\n"
            )
            for f in past.get("findings", []):
                history_block += (
                    f"- [{f.get('severity')}] {f.get('what')} "
                    f"(at: {f.get('where')}) → fix: {f.get('fix')}\n"
                )
        history_block += (
            "\nThe coder has attempted to fix these issues since the last review. "
            "Focus on whether the fixes landed. Only report an issue if it is "
            "STILL VISIBLY PRESENT in the current renders. Do not re-report "
            "issues that have been resolved. If all previous issues are fixed "
            "and no new critical problems exist, return verdict 'looks_good'.\n"
        )

    task = (
        f"Review the scene in {path.name}.\n"
        f"Focus: {focus or 'general review'}\n"
        f"Call look() to view renders."
        f"{history_block}"
    )
    final_text = _run_subagent_loop(
        agent, task, files=design_files or None, label="scene-reviewer", max_rounds=session.budget * 2 + 4
    )

    claim = extract_last_json(final_text) or {}
    best = session.best()
    if best is None or not best.ok:
        return {"ok": False, "error": best.error if best else "Review failed to render", "script": str(path)}

    seen: dict[str, None] = {}
    for a in session.attempts:
        for p in a.previews:
            seen[p] = None
    previews = list(seen.keys())

    return {
        "ok": True,
        # No parseable result block means the reviewer ran out of rounds: that is "unknown", not "good".
        "verdict": claim.get("verdict") or "unknown",
        "findings": claim.get("findings", []),
        "reads_as": claim.get("reads_as", ""),
        **({} if claim else {"note": "The reviewer did not return a result block; look at the attached renders yourself."}),
        "preview": previews[0] if previews else "",
        "previews": previews,
        "attempts": session.spent,
    }


__all__ = [
    "bind", "binding", "Binding", "design", "design_material",
    "design_lighting", "review_scene", "DesignSession", "Attempt",
    "call_expr", "material_expr", "load_prompt", "SEED_KEY", "SURFACE_OK",
]
