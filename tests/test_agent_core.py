"""The ai.Agent tool loop: what a stop, a repeated call, an unknown tool and an interrupted turn do to the conversation."""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from ai import Agent, AgentCancelled, ToolCall, ToolKit


def _kit(**fns):
    kit = ToolKit.__new__(ToolKit)
    kit._agent = None
    kit._declarations = []
    kit._handlers = dict(fns)
    kit.max_loops = 10
    return kit


def test_a_stop_raised_inside_a_tool_reaches_the_caller():
    def long_tool():
        raise AgentCancelled("stopped")
    with pytest.raises(AgentCancelled):
        _kit(long_tool=long_tool).run(ToolCall(name="long_tool"))


def test_a_failing_tool_is_reported_to_the_model_not_raised():
    def bad():
        raise RuntimeError("disk full")
    out = _kit(bad=bad).run(ToolCall(name="bad")).output
    assert out == {"error": "disk full"}


def test_an_unknown_tool_name_answers_with_the_real_names():
    out = _kit(alpha=lambda: 1, beta=lambda: 2).run(ToolCall(name="gamma")).output
    assert "no tool called 'gamma'" in out["error"] and "alpha, beta" in out["error"]


def test_every_call_is_answered_but_identical_calls_run_once():
    runs = []
    def make(x=0):
        runs.append(x)
        return {"made": x}
    kit = _kit(make=make)
    results = kit.run_all([ToolCall(name="make", args={"x": 1}, id="a"), ToolCall(name="make", args={"x": 1}, id="b"), ToolCall(name="make", args={"x": 2}, id="c")])
    assert len(results) == 3 and runs == [1, 2]
    assert [r.output["made"] for r in results] == [1, 1, 2]


def _agent():
    return object.__new__(Agent)


def _interrupted_history():
    return [
        {"role": "user", "parts": [{"text": "make two things"}]},
        {"role": "model", "parts": [{"functionCall": {"name": "make_a", "args": {}}}, {"functionCall": {"name": "make_b", "args": {}}}]},
    ]


def test_repair_answers_calls_left_without_a_response():
    a = _agent()
    hist = _interrupted_history()
    assert a.repair_history(hist) == 2
    assert [p["functionResponse"]["name"] for p in hist[-1]["parts"]] == ["make_a", "make_b"] and hist[-1]["role"] == "user"
    assert a.repair_history(hist) == 0                                    # idempotent


def test_repair_fills_only_the_missing_response():
    a = _agent()
    hist = _interrupted_history() + [{"role": "user", "parts": [{"functionResponse": {"name": "make_a", "response": {"ok": 1}}}]}]
    assert a.repair_history(hist) == 1
    names = [p["functionResponse"]["name"] for p in hist[-1]["parts"]]
    assert sorted(names) == ["make_a", "make_b"]


def test_a_repaired_history_has_an_output_for_every_codex_call():
    a = _agent()
    hist = _interrupted_history()
    a.repair_history(hist)
    items = a._trace_to_codex_input(hist)
    calls = {i["call_id"] for i in items if i["type"] == "function_call"}
    outs = {i["call_id"] for i in items if i["type"] == "function_call_output"}
    assert calls and calls == outs
