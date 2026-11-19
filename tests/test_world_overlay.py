import json, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import pytest
from kernel.world_overlay import compose, OverlayError, overlays_hash

XML = '''<mujoco model="w"><compiler meshdir="assets"/><asset><mesh name="m" file="rock.obj"/></asset>
<worldbody><geom name="floor" type="plane" size="5 5 .1"/><geom name="old_wall" type="box" size="1 1 1"/></worldbody></mujoco>'''


def _setup(tmp_path, overlay):
    w = tmp_path / "world"; w.mkdir(); (w / "world.xml").write_text(XML)
    o = tmp_path / "overlays"; o.mkdir(); (o / "01.json").write_text(json.dumps(overlay))
    return w / "world.xml", o


def test_compose_applies_all_operations(tmp_path):
    x, o = _setup(tmp_path, {"gravity": [0, 0, -3.7], "set": [{"name": "floor", "attrs": {"friction": "0.5 0.01 0.001"}}],
                              "remove": ["old_wall"],
                              "add": [{"parent": "worldbody", "tag": "body", "attrs": {"name": "ramp", "pos": "2 0 0"},
                                       "children": [{"tag": "geom", "attrs": {"type": "box", "size": "1 .5 .1"}}]}]})
    out = compose(x, o, tmp_path / "cache" / "c.xml"); t = out.read_text()
    assert 'gravity="0.0 0.0 -3.7"' in t and 'friction="0.5 0.01 0.001"' in t and "old_wall" not in t and 'name="ramp"' in t
    assert f'file="{(tmp_path / "world" / "assets" / "rock.obj")}"' in t and "meshdir" not in t
    assert "old_wall" in x.read_text()                       # pinned world untouched


def test_no_overlays_returns_pinned(tmp_path):
    w = tmp_path / "world"; w.mkdir(); (w / "world.xml").write_text(XML)
    assert compose(w / "world.xml", tmp_path / "overlays", tmp_path / "c.xml") == w / "world.xml"
    assert overlays_hash(tmp_path / "overlays") is None


@pytest.mark.parametrize("bad", [{"nope": 1}, {"remove": ["ghost"]}, {"set": [{"name": "ghost", "attrs": {}}]}, {"add": [{"parent": "ghost", "tag": "geom"}]}])
def test_bad_overlays_fail_clearly(tmp_path, bad):
    x, o = _setup(tmp_path, bad)
    with pytest.raises(OverlayError):
        compose(x, o, tmp_path / "c.xml")


def test_composed_world_loads_in_mujoco(tmp_path):
    mujoco = pytest.importorskip("mujoco")
    w = tmp_path / "world"; w.mkdir()
    (w / "world.xml").write_text('<mujoco><worldbody><geom name="floor" type="plane" size="5 5 .1"/></worldbody></mujoco>')
    o = tmp_path / "overlays"; o.mkdir()
    (o / "a.json").write_text(json.dumps({"add": [{"parent": "worldbody", "tag": "body", "attrs": {"name": "b", "pos": "0 0 1"},
        "children": [{"tag": "freejoint"}, {"tag": "geom", "attrs": {"type": "sphere", "size": ".1"}}]}]}))
    m = mujoco.MjModel.from_xml_path(str(compose(w / "world.xml", o, tmp_path / "c.xml")))
    assert m.nbody == 2


def test_ambiguous_name_needs_a_tag(tmp_path):
    import json
    w = tmp_path / "world.xml"
    w.write_text("<mujoco><worldbody><body name='floor'><geom name='floor' size='1'/></body></worldbody></mujoco>")
    o = tmp_path / "overlays"; o.mkdir()
    (o / "a.json").write_text(json.dumps({"set": [{"name": "floor", "attrs": {"friction": "1 0 0"}}]}))
    with pytest.raises(OverlayError, match="tag"):
        compose(w, o, tmp_path / "c.xml")
    (o / "a.json").write_text(json.dumps({"set": [{"name": "floor", "tag": "geom", "attrs": {"friction": "1 0 0"}}]}))
    assert "friction=\"1 0 0\"" in compose(w, o, tmp_path / "c.xml").read_text()
