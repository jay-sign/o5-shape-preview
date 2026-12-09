"""Every kit workflow runs its own agent; the kit is the agent's equipment."""
import json
import types

import pytest

from project import Project
from workflows import _kit_agent
from workflows.base import WorkflowContext
from workflows.registry import default_registry


class _Tools:
    def __init__(self):
        self.found = {}

    def add(self, fn, description=None):
        self.found[fn.__name__] = fn

    def include(self, *_):
        pass


class _Agent:
    def __init__(self):
        self.tools = _Tools()


def _ctx(tmp_path):
    return WorkflowContext(project=Project(tmp_path / "p"), reporter=None, cancel_token=lambda: False)


def _patch(monkeypatch, script):
    """The agent is replaced by a script that calls the agent's tools directly."""
    seen = {}

    def factory():
        return lambda prompt_name: _Agent()

    def loop(self, agent, prompt, files=None, ctx=None):
        seen["prompt"], seen["tools"] = prompt, sorted(agent.tools.found)
        script(agent.tools.found)
        return types.SimpleNamespace(text="Ran a draft then the final; the planet changed the creature.")

    monkeypatch.setattr(_kit_agent, "_make_agent", factory)
    from workflows.experiment_simulation import ExperimentSimulationWorkflow
    monkeypatch.setattr(ExperimentSimulationWorkflow, "_execute_agent_loop", loop)
    return seen


def test_all_domain_workflows_declare_their_kit():
    kits = {w.id: w.kit for w in default_registry().all() if w.kit}
    assert set(kits) == {
        "alien_life",
        "chain_reaction",
        "creature_morphology",
        "crowd_evacuation",
        "driving_navigation",
        "ecosystem_pond",
        "impact_damage",
        "origin_complexity",
        "city_outbreak",
        "society_rules",
        "robot_course",
        "slime_race",
        "soft_creatures",
        "stadium_event",
        "village_life",
        "voting_systems",
    }


def test_the_agent_gets_the_playbook_the_references_and_the_engine_as_its_tool(tmp_path, monkeypatch):
    wf = default_registry().get("alien_life")
    ctx = _ctx(tmp_path)
    seen = _patch(monkeypatch, lambda t: t["run_alien_life"](planet="mars", steps=1000, seeds=1))
    out = json.loads(_kit_agent.kit_agent_tool(wf, ctx)(brief="Would a cell survive on Mars?"))
    assert out["success"] and out["agent_summary"].startswith("Ran a draft")
    assert "Would a cell survive on Mars?" in seen["prompt"] and "Alien life kit" in seen["prompt"] and "- planets (kit)" in seen["prompt"]
    assert seen["tools"] == ["read_reference", "run_alien_life"]


def test_the_main_agents_tool_takes_a_brief_and_documents_it(tmp_path):
    fn = _kit_agent.kit_agent_tool(default_registry().get("chain_reaction"), _ctx(tmp_path))
    assert fn.__name__ == "run_chain_reaction" and "brief" in fn.__doc__


def test_the_last_good_run_is_the_result_and_the_run_limit_holds(tmp_path, monkeypatch):
    wf = default_registry().get("alien_life")

    def script(t):
        for _ in range(_kit_agent.MAX_DRAFTS):
            t["run_alien_life"](planet="mars", steps=1000, seeds=1)
        extra = json.loads(t["run_alien_life"](planet="mars", steps=1000, seeds=1))
        assert not extra["success"] and "limit" in extra["summary"]

    _patch(monkeypatch, script)
    assert json.loads(_kit_agent.kit_agent_tool(wf, _ctx(tmp_path))(brief="x"))["success"]


def test_the_agent_can_read_the_users_reference(tmp_path, monkeypatch):
    wf = default_registry().get("alien_life")
    ctx = _ctx(tmp_path)
    ctx.project.references_dir.mkdir(parents=True, exist_ok=True)
    (ctx.project.references_dir / "my_notes.json").write_text('{"hello": 1}')
    got = {}
    _patch(monkeypatch, lambda t: got.update(a=t["read_reference"]("my_notes"), b=t["read_reference"]("nope")))
    _kit_agent.kit_agent_tool(wf, ctx)(brief="x")
    assert '"hello"' in got["a"] and "No reference" in got["b"]


def test_without_an_agent_the_workflow_still_runs_with_defaults(tmp_path, monkeypatch):
    wf = default_registry().get("alien_life")
    monkeypatch.setattr(_kit_agent, "_make_agent", lambda: (_ for _ in ()).throw(RuntimeError("no credentials")))
    monkeypatch.setattr(wf.__class__, "as_tool", lambda self, ctx: (lambda **kw: json.dumps({"success": True, "summary": "ok", "kw": kw})))
    out = json.loads(_kit_agent.kit_agent_tool(wf, _ctx(tmp_path))(brief="x"))
    assert out["success"] and "could not start" in out["agent_note"]


def test_each_call_gets_its_own_draft_budget_and_result(tmp_path, monkeypatch):
    wf = default_registry().get("alien_life")
    calls = {"n": 0}

    def script(t):
        calls["n"] += 1
        if calls["n"] == 1:
            for _ in range(_kit_agent.MAX_DRAFTS):
                t["run_alien_life"](planet="mars", steps=1000, seeds=1)
        # the second call runs nothing at all

    _patch(monkeypatch, script)
    fn = _kit_agent.kit_agent_tool(wf, _ctx(tmp_path))
    assert json.loads(fn(brief="first"))["success"]
    second = json.loads(fn(brief="second"))
    assert not second["success"] and "without running" in second["summary"]   # not the first call's result
