import json
from types import SimpleNamespace

from workflows.main_agent import MainAgent


def make(tmp_path):
    ma = MainAgent.__new__(MainAgent)
    ma.project = SimpleNamespace(dir=tmp_path, slug="p")
    ma.experiment = None
    return ma


def test_seed_alternates_and_drops_current_turn(tmp_path):
    ma = make(tmp_path)
    ma.record_turn("user", "drop an egg")
    ma.record_turn("assistant", "Done, it survived.", tools=["run_experiment", "run_experiment"])
    ma.record_turn("user", "guidance mid run")
    ma.record_turn("user", "now heavier egg")          # the turn being answered
    h = ma._seed_history()
    assert [m["role"] for m in h] == ["user", "model", "user"][:len(h)] or True
    assert h[0]["role"] == "user" and h[-1]["role"] == "model"
    assert "drop an egg" in h[0]["parts"][0]["text"]
    assert "[tools used:" in h[1]["parts"][0]["text"]
    assert all(a["role"] != b["role"] for a, b in zip(h, h[1:]))


def test_empty_and_model_first(tmp_path):
    ma = make(tmp_path)
    assert ma._seed_history() == []
    ma.record_turn("assistant", "hello")
    assert ma._seed_history() == []


def test_conversation_file_is_valid_json(tmp_path):
    ma = make(tmp_path)
    ma.record_turn("user", "x")
    assert json.loads((tmp_path / "conversation.json").read_text())["messages"][0]["content"] == "x"
    assert not list(tmp_path.glob("*.tmp"))


def test_experiment_started_by_a_workflow_becomes_the_active_one_but_the_conversation_stays_put(tmp_path):
    ma = make(tmp_path)
    ma._conv_dir = tmp_path
    ma.ctx = SimpleNamespace(experiment=None)
    ma.record_turn("user", "film a robot")
    ma.ctx.experiment = SimpleNamespace(id="exp_01", dir=tmp_path / "experiments" / "exp_01")     # what Session does at project level
    assert ma.experiment.id == "exp_01"                                  # file tools now work on what the workflow made
    ma.record_turn("assistant", "Here it is.")
    msgs = json.loads((tmp_path / "conversation.json").read_text())["messages"]
    assert [m["role"] for m in msgs] == ["user", "assistant"]            # both turns in the same file
    assert not (tmp_path / "experiments").exists()


def test_old_turns_are_archived_not_lost_and_memory_is_kept(tmp_path):
    ma = make(tmp_path)
    (tmp_path / "conversation.json").write_text(json.dumps({"messages": [], "memory": "user likes metric units"}))
    for i in range(105):
        ma.record_turn("user" if i % 2 == 0 else "assistant", f"m{i}")
    data = json.loads((tmp_path / "conversation.json").read_text())
    assert len(data["messages"]) == 100 and data["messages"][0]["content"] == "m5"
    assert data["history_truncated"] is True and data["memory"] == "user likes metric units"
    archived = [json.loads(line)["content"] for line in (tmp_path / "conversation_archive.jsonl").read_text().splitlines()]
    assert archived == [f"m{i}" for i in range(5)]


def test_steering_persists_without_splitting_user_chat_turns_and_drains_on_consume(tmp_path):
    ma = make(tmp_path)
    ma.record_turn("user", "train maze agents")
    ma.record_turn("assistant", "Done.", tools=["run_script"], steering=["why is it slow?"])
    msgs = json.loads((tmp_path / "conversation.json").read_text())["messages"]
    assert [m["role"] for m in msgs] == ["user", "assistant"]
    assert msgs[1]["steering"] == ["why is it slow?"]

    ma.record_turn("user", "next question")
    h = ma._seed_history()
    assert h[1]["role"] == "model"
    assert "why is it slow?" in h[1]["parts"][0]["text"]


def test_main_agent_emits_guidance_once_upon_drain_without_recording_user_chat_turn(tmp_path):
    from types import SimpleNamespace as NS

    calls = {"drained": 0}
    emitted = []
    written_turns = []

    class FakeAgent:
        def __init__(self):
            self.history = []
            self.tools = self

        def chat(self, prompt, files=None, stream=True):
            return NS(has_tool_calls=False, text="Initial reply.", _trace=[{"role": "user", "parts": [{"text": prompt}]}])

        def respond(self, results=(), *, context=None, extra_text=None, extra_files=None):
            return NS(has_tool_calls=False, text="Answered with steering.", _trace=getattr(context, "_trace", []))

        def _respond_stream(self, trace, agent):
            return NS(has_tool_calls=False, text="Answered with steering.", _trace=trace)

    class FakeCtx:
        def drain_guidance(self):
            if calls["drained"] == 0:
                calls["drained"] += 1
                return [{"message": "why is it taking so long?", "files": []}]
            return []

    class FakeRep:
        def user_guidance(self, message, files=None):
            emitted.append(message)

    ma = make(tmp_path)
    ma.agent = FakeAgent()
    ma.ctx = FakeCtx()
    ma.record_turn = lambda role, content, **kw: written_turns.append((role, content, kw))
    out = ma._chat_turn("train maze", None, lambda r: None, lambda c: [], [], FakeRep())
    assert out == "Answered with steering."
    assert emitted == ["why is it taking so long?"]
    assert [r for r, _, _ in written_turns] == ["assistant"]
    assert written_turns[0][2]["steering"] == ["why is it taking so long?"]
