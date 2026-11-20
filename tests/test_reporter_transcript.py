import server


def _reporter():
    r = server.JsonReporter.__new__(server.JsonReporter)
    import threading
    r._lock = threading.Lock()
    r._entries, r._experiment_entries, r._experiment_index, r._index = [], None, {}, {}
    r._accumulated_text, r._segment_text, r._turn = [], [], 0
    r._pending = 0
    r.flush = lambda *a, **k: None
    r._emit = lambda *a, **k: None
    return r


def test_each_message_is_saved_in_order_and_entries_carry_their_turn():
    r = _reporter()
    r._add({"type": "user_turn", "text": "hi"})
    r.text("Let me look. ")
    r.text("First step.")
    r.flush_text()                       # what tool_started does before adding a tool
    r._add({"type": "tool", "name": "read_file"})
    r.text("All done.")
    r.text_done()
    r._add({"type": "user_turn", "text": "again"})
    r.text("Second turn.")
    r.text_done()

    kinds = [(e["type"], e.get("text", e.get("name")), e["turn"]) for e in r._entries]
    assert kinds == [
        ("user_turn", "hi", 1),
        ("assistant_text", "Let me look. First step.", 1),
        ("tool", "read_file", 1),
        ("assistant_text", "All done.", 1),
        ("user_turn", "again", 2),
        ("assistant_text", "Second turn.", 2),
    ]


def test_blank_segment_is_not_saved():
    r = _reporter()
    r.text("   ")
    r.flush_text()
    assert r._entries == []
