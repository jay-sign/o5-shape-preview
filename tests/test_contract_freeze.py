from project import Project
from workflows import _contract

GOOD = "# Experiment: t\n"


def make(tmp_path):
    e = Project(tmp_path / "p").experiment(prompt="t")
    e.design_path.write_text(GOOD)
    return e


def test_freeze_blocks_and_restores(tmp_path):
    e = make(tmp_path)
    _contract.freeze(e)
    try:
        e.design_path.write_text("tampered")
        wrote = True
    except PermissionError:
        wrote = False
    if wrote:                                   # running as root ignores the read-only bit; the copy still protects us
        msgs = []
        assert _contract.restore_if_changed(e, msgs.append) and msgs
    assert e.design_path.read_text() == GOOD
    assert _contract.restore_if_changed(e) is False


def test_deleted_contract_is_restored(tmp_path):
    e = make(tmp_path)
    _contract.freeze(e)
    _contract._set_mode(e.design_path, True)
    e.design_path.unlink()
    assert _contract.restore_if_changed(e) and e.design_path.read_text() == GOOD


def test_refresh_takes_current_text(tmp_path):
    e = make(tmp_path)
    _contract.freeze(e)
    _contract.unfreeze(e)
    e.design_path.write_text("user edit")
    _contract.freeze(e, refresh=True)
    assert _contract.restore_if_changed(e) is False


def test_invalid_contract_gets_one_repair_then_fails(tmp_path):
    e = make(tmp_path)
    calls = []
    try:
        _contract.ensure_valid(e, calls.append)
        raised = False
    except RuntimeError as exc:
        raised = "invalid" in str(exc)
    assert len(calls) == 1 and raised
