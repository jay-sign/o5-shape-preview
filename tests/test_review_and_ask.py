import threading
from types import SimpleNamespace as R

from review import parse_review, worker_feedback, ReviewVerdict


def test_review_fails_closed():
    assert parse_review(R(json=None, text="no verdict here"), 1).verdict == ReviewVerdict.FAIL
    assert parse_review(R(json={"verdict": "nope"}, text=""), 1).verdict == ReviewVerdict.FAIL
    assert parse_review(R(json=None, text="**Verdict:** PASS"), 1).verdict == ReviewVerdict.PASS


def test_round_number_forced_and_feedback_never_empty():
    r = parse_review(R(json={"verdict": "FAIL", "round_number": 7, "summary": "bad"}, text=""), 2)
    assert r.round_number == 2
    assert "bad" in worker_feedback(r, "artifacts")


def test_answer_is_not_replayed_as_guidance(tmp_path):
    from world import World
    w = World.__new__(World)
    w.reporter = None
    w._pending_question = {"id": "q"}
    w._answer_event = threading.Event()
    w._user_answer = None
    w._guidance_lock = threading.Lock()
    w._pending_guidance = []
    import queue
    w._guidance_queue = queue.Queue()
    w.inject_guidance("Hard-boiled")
    assert w._user_answer == "Hard-boiled" and w._pending_guidance == []
    w.inject_guidance("also use steel")          # no open question: ordinary guidance
    assert len(w._pending_guidance) == 1


def test_inject_guidance_queues_without_early_emit_and_cancels_cleanly():
    import queue
    from world import World

    events = []
    class Rep:
        def user_guidance(self, msg, files=None):
            events.append((msg, files or []))

    w = World.__new__(World)
    w.reporter = Rep()
    w._pending_question = None
    w._answer_event = threading.Event()
    w._user_answer = None
    w._guidance_lock = threading.Lock()
    w._pending_guidance = []
    w._guidance_queue = queue.Queue()

    # Queueing must NOT emit user_guidance immediately (keeps the frontend Queued indicator alive until consumed)
    w.inject_guidance("make maze darker", files=[])
    assert events == []
    assert len(w._pending_guidance) == 1

    w.inject_guidance("add holly")
    w.cancel_guidance("make maze darker")
    drained = w._drain_pending_guidance()
    assert [d["message"] for d in drained] == ["add holly"]
    assert w._pending_guidance == [] and events == []


def test_ask_timeout_is_reported(monkeypatch, tmp_path):
    import world
    monkeypatch.setattr(world, "ASK_TIMEOUT_S", 0)
    w = world.World.__new__(world.World)
    w.reporter = None
    w._cancelled = False
    w._pending_question = None
    w._answer_event = threading.Event()
    w._user_answer = None
    w._active_env = None
    out = w.ask_user("Raw or cooked?", ["Raw", "Cooked"])
    assert out.startswith("Raw") and "did not answer" in out
