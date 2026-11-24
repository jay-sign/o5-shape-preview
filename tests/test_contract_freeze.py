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


def test_review_rounds_follow_the_contract(tmp_path):
    e = make(tmp_path)
    assert _contract.review_rounds(e) == 2                                   # a contract that says nothing: one revision
    for declared, rounds in ((0, 1), (1, 2), (3, 4), (9, 4)):
        e.design_path.write_text(GOOD + f"\n```yaml budget\nmax_runs: 5\nmax_wall_clock_min: 5\nmax_revision_rounds: {declared}\n```\n")
        assert _contract.review_rounds(e) == rounds, declared


def test_artifact_list_includes_subfolders_like_replay_data(tmp_path):
    e = make(tmp_path)
    (e.artifacts_dir / "replay_data").mkdir(parents=True)
    (e.artifacts_dir / "replay_data" / "run.json").write_text("{}")
    (e.artifacts_dir / "report.md").write_text("x")
    (e.artifacts_dir / ".hidden").write_text("x")
    assert _contract.list_artifacts(e) == ["replay_data/run.json", "report.md"]
