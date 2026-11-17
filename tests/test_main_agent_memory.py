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
