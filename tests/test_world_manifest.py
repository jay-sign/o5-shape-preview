import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from kernel import world_bundle as wb
from kernel.world_manifest import derive_from_mjcf, ensure_manifest, load_manifest

XML = '''<mujoco model="yard"><option gravity="0 0 -3.7"/><worldbody>
<geom name="floor" type="plane" size="20 10 .1"/><body name="ramp_1"><geom name="ramp_geom" type="box" size="1 1 .1"/></body>
<light name="sun"/></worldbody></mujoco>'''


def test_derive(tmp_path):
    (tmp_path / "world.xml").write_text(XML)
    m = derive_from_mjcf(tmp_path / "world.xml")
    assert m.name == "yard" and m.gravity == [0, 0, -3.7] and m.bounds == {"min": [-20, -10], "max": [20, 10]}
    assert m.forms == {"mjcf": "world.xml"}
    assert [e.id for e in m.find(role="slope")] == ["ramp_1", "ramp_geom"] and m.find(role="ground")[0].id == "floor"


def test_manifest_travels_with_pinned_world(tmp_path):
    p = tmp_path / "p"; e = p / "experiments" / "e"; e.mkdir(parents=True)
    (p / "world.xml").write_text(XML)
    ensure_manifest(p)
    wb.snapshot_world(p, e)
    assert load_manifest(e / "world").gravity == [0, 0, -3.7] and wb.verify_world(e) == []
    assert "world.json" in wb.read_lock(e)["files"]


def test_no_world_no_manifest(tmp_path):
    assert ensure_manifest(tmp_path) is None
