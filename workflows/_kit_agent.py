"""Each kit workflow runs its own agent (design.md: workflows have agents, kits are the agent's equipment).

``kit_agent_tool(workflow, ctx)`` wraps the workflow's typed engine tool (the one that already documents every parameter)
as the agent's simulation tool. The main agent calls the wrapper with a brief; the agent reads the kit's playbook and
references, drafts, looks, adjusts and runs the final; the last successful run is what the workflow returns.
"""
from __future__ import annotations

import inspect
import json
import os
from pathlib import Path
from typing import Any, Callable

from tools import vision_tools

from .base import BaseWorkflow, WorkflowContext

_PACKAGE_DIR = Path(__file__).resolve().parent.parent
MAX_DRAFTS = 4          # up to 3 drafts plus 1 final run (matches prompts/kit_agent.md)


def _make_agent(model: str | None = None, *, base_dir: Path | None = None, client_type: str | None = None):
    """The agent factory; replaced in tests."""
    from ai import Agent
    from model_config import resolve_runtime_ai_choice
    ai_choice = resolve_runtime_ai_choice(
        model_override=model,
        client_type_override=client_type,
        base_dir=base_dir,
    )
    return Agent(
        model=ai_choice["model"],
        client_type=ai_choice["client_type"],
        prompts_dir=_PACKAGE_DIR / "prompts",
        primary_account=ai_choice["primary_account"],
        codex_reasoning_effort=ai_choice["codex_reasoning_effort"],
        fallback_to_web=ai_choice["fallback_to_web"],
    )


def _first_message(wf: BaseWorkflow, kit, project, brief: str, engine_doc: str) -> str:
    refs = kit.references(project) if kit else []
    lines = [f"- {r['name']} ({r['source']})" for r in refs] or ["- none"]
    return (f"## Brief\n{brief.strip() or 'Run the workflow with sensible defaults.'}\n\n"
            f"## Workflow\n{wf.title}: {wf.description}\n\n"
            f"## Your tool\n`{wf.tool_name}`\n{engine_doc}\n\n"
            f"## References you can read with `read_reference` (the user's own first)\n" + "\n".join(lines)
            + (f"\n\n## Playbook\n{kit.playbook()}" if kit else ""))


def kit_agent_tool(wf: BaseWorkflow, ctx: WorkflowContext) -> Callable:
    """The tool the main agent sees: ``<tool_name>(brief)``. It runs the workflow's own agent."""
    from kits import base as kits_base
    from ._args import forgiving
    engine = forgiving(wf.as_tool(ctx))
    engine_doc = inspect.getdoc(engine) or ""
    import importlib
    importlib.import_module(f"kits.{wf.kit}")        # registers the kit
    kit = kits_base.get(wf.kit)
    state: dict[str, Any] = {"runs": 0, "last_ok": None, "last": None}

    def simulate(**kwargs) -> str:
        if state["runs"] >= MAX_DRAFTS:
            return json.dumps({"success": False, "summary": f"Run limit reached ({MAX_DRAFTS}). Finish with the last good result."})
        state["runs"] += 1
        out = engine(**kwargs)
        try:
            res = json.loads(out)
        except Exception:
            res = {"success": False, "summary": str(out)}
        state["last"] = res
        if isinstance(res, dict) and res.get("success"):
            state["last_ok"] = res
        return out

    # the agent's tool keeps the engine's name, signature and docstring, so every parameter is documented
    simulate.__name__ = engine.__name__
    simulate.__doc__ = engine.__doc__
    simulate.__signature__ = inspect.signature(engine)
    simulate.__annotations__ = dict(getattr(engine, "__annotations__", {}))

    def read_reference(name: str) -> str:
        """Read one reference file by name (as listed in the first message).

        Args:
            name: The reference name without extension.
        """
        for r in (kit.references(ctx.project) if kit else []):
            if r["name"] == name:
                p = Path(r["path"])
                if p.suffix.lower() in (".json", ".md", ".txt", ".csv"):
                    return p.read_text(encoding="utf-8", errors="replace")[:20000]
                return f"{p.name} is a {p.suffix} asset; the workflow uses it by name, it cannot be read as text."
        return f"No reference called '{name}'."

    def runner(brief: str = "") -> str:
        from .experiment_simulation import ExperimentSimulationWorkflow
        state.update(runs=0, last_ok=None, last=None)       # each call is its own job: no draft budget or result carried over
        note = ""
        try:
            chosen_model = getattr(ctx, "model", None)
            chosen_ct = getattr(ctx, "client_type", None)
            cfg_dir = getattr(ctx, "ai_config_dir", None) or getattr(ctx, "compute_config_dir", None)
            try:
                base = _make_agent(chosen_model, base_dir=cfg_dir, client_type=chosen_ct)
            except TypeError:
                try:
                    base = _make_agent(chosen_model)
                except TypeError:
                    base = _make_agent()
            effort = getattr(ctx, "codex_reasoning_effort", None)
            if effort and hasattr(base, "codex_reasoning_effort"):
                base.codex_reasoning_effort = effort
            if chosen_model:
                if hasattr(base, "set_model"):
                    base.set_model(chosen_model)
                else:
                    base.model = chosen_model
            rep = getattr(ctx, "reporter", None)
            if rep and hasattr(rep, "warning"):
                base.on_warning = rep.warning
            agent = base("kit_agent.md")
        except Exception as exc:
            agent = None
            note = f"The workflow agent could not start ({type(exc).__name__}); ran the workflow with its defaults instead."
        if agent is None:
            out = simulate()
            try:
                res = json.loads(out)
                res["agent_note"] = note
                return json.dumps(res, indent=2, default=str)
            except Exception:
                return out
        agent.tools.include(vision_tools)
        agent.tools.add(simulate)
        agent.tools.add(read_reference)
        loop = ExperimentSimulationWorkflow()
        rep = getattr(ctx, "reporter", None)
        kit_ok = False
        try:
            last = loop._execute_agent_loop(agent, _first_message(wf, kit, ctx.project, brief, engine_doc), ctx=ctx)
            final = (getattr(last, "text", "") or "").strip()
            last_res = state["last"] if isinstance(state["last"], dict) else None
            if last_res and last_res.get("hand_over"):
                res = last_res
            else:
                res = state["last_ok"] or last_res or {"success": False, "summary": "The workflow agent finished without running the simulation."}
            res = dict(res)
            if final:
                res["agent_summary"] = final
            kit_ok = bool(res.get("success", True))
            return json.dumps(res, indent=2, default=str)
        finally:
            if rep and hasattr(rep, "phase_ended"):
                rep.phase_ended(ok=kit_ok)

    runner.__name__ = wf.tool_name
    runner.__doc__ = (f"{wf.title}: runs this workflow's own agent, which reads the kit's playbook and references, drafts, checks "
                      f"and runs the final.\n\n{wf.description}\n\nArgs:\n    brief: What the user wants, in their words, with every number, "
                      f"name and constraint they gave, and whether the result is a quick look or a keeper.")
    return runner
