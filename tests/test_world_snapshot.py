import os, sys, types
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import pytest
from kernel import world_bundle as wb
from tools.fs_policy import FsPolicy, write_text


@pytest.fixture
def proj(tmp_path):
    p = tmp_path / "proj"; (p / "assets").mkdir(parents=True); e = p / "experiments" / "e1"; e.mkdir(parents=True)
    (p / "world.xml").write_text("<mujoco model='w'/>"); (p / "assets" / "small.obj").write_text("v 0 0 0")
    (p / "assets" / "big.glb").write_bytes(b"x" * 2048)
    return p, e, tmp_path / "blobs", tmp_path / "hist"


def test_snapshot_pins_and_hashes(proj):
    p, e, blobs, _ = proj
    d = wb.snapshot_world(p, e, blob_dir=blobs, large_bytes=1024)
    assert (d / "world.xml").read_text() == "<mujoco model='w'/>"
    lock = wb.read_lock(e)
    assert set(lock["files"]) == {"world.xml", "assets/small.obj", "assets/big.glb"}
    assert lock["files"]["assets/big.glb"]["mode"] == "blob" and (blobs / lock["files"]["assets/big.glb"]["sha256"]).is_file()
    assert wb.verify_world(e) == []


def test_project_change_does_not_leak_into_old_experiment(proj):
    p, e, blobs, _ = proj
    wb.snapshot_world(p, e, blob_dir=blobs)
    (p / "world.xml").write_text("<mujoco model='CHANGED'/>")
    assert "CHANGED" not in wb.world_xml(e, p).read_text()           # pinned
    e2 = p / "experiments" / "e2"; e2.mkdir()
    assert "CHANGED" in wb.world_xml(e2, p).read_text()                # a new experiment sees the new world


def test_tamper_detected(proj):
    p, e, blobs, _ = proj
    wb.snapshot_world(p, e)
    f = e / "world" / "world.xml"; os.chmod(f, 0o644); f.write_text("<evil/>")
    assert wb.verify_world(e) == ["modified: world.xml"]
    with pytest.raises(wb.WorldError):
        wb.world_xml(e, p)


def test_no_project_world(tmp_path):
    p = tmp_path / "p"; e = p / "experiments" / "e"; e.mkdir(parents=True)
    assert wb.snapshot_world(p, e) is None and wb.world_xml(e, p) is None


def test_agent_cannot_write_pinned_world_but_can_overlay(proj):
    p, e, blobs, _ = proj
    wb.snapshot_world(p, e)
    app = e.parent.parent / "app"; [(app / n).mkdir(parents=True) for n in ("temp", "cache", "jobs", "backups")]
    pol = FsPolicy.for_experiment(types.SimpleNamespace(dir=e, temp_dir=app / "temp", cache_dir=app / "cache", jobs_dir=app / "jobs", backups_dir=app / "backups"), types.SimpleNamespace(dir=p))
    assert write_text(pol, "world/world.xml", "x").startswith("Error")
    assert write_text(pol, "overlays/ramp.json", "{}").startswith("Successfully")
    assert "model='w'" in (e / "world" / "world.xml").read_text()


def test_promote_requires_confirmation_and_keeps_history(proj):
    p, e, blobs, hist = proj
    wb.snapshot_world(p, e)
    with pytest.raises(wb.WorldError):
        wb.promote_world(p, e, confirmed=False, history_dir=hist)
    # simulate project drifting, then promote the experiment's world back
    (p / "world.xml").write_text("<mujoco model='drift'/>")
    r = wb.promote_world(p, e, confirmed=True, history_dir=hist)
    assert r["changed"] == ["world.xml"]
    assert "model='w'" in (p / "world.xml").read_text()
    assert "drift" in (Path(r["previous_world"]) / "world.xml").read_text()
