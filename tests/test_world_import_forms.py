import json
import struct
import zlib

import pytest

from kernel.world_import import WorldImportError, import_world, refresh_manifest
from kernel.world_manifest import detect_forms, ensure_manifest, load_manifest


def _png(path, w=8, h=5):
    def chunk(t, d):
        return struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d) & 0xFFFFFFFF)
    raw = b"".join(b"\x00" + b"\xff\x00\x00" * w for _ in range(h))
    path.write_bytes(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0)) + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b""))


XML = '<mujoco model="m"><worldbody><geom name="floor" type="plane" size="3 2 .1"/></worldbody></mujoco>'


def test_png_world_is_2d_with_bounds(tmp_path):
    src = tmp_path / "map.png"
    _png(src, 40, 25)
    proj, hist = tmp_path / "p", tmp_path / "h"
    res = import_world(proj, src, history_dir=hist)
    assert res["form"] == "raster2d" and (proj / "world.png").is_file()
    m = load_manifest(proj)
    assert m.dimension == "2d" and m.gravity is None and m.bounds["max"] == [40.0, 25.0]
    assert detect_forms(proj) == {"raster2d": "world.png"}


def test_svg_world_reads_viewbox(tmp_path):
    src = tmp_path / "m.svg"
    src.write_text('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 120 80"></svg>')
    import_world(tmp_path / "p", src, history_dir=tmp_path / "h")
    m = load_manifest(tmp_path / "p")
    assert m.dimension == "2d" and m.bounds["max"] == [120.0, 80.0]


def test_mjcf_import_derives_manifest_and_keeps_old_file(tmp_path):
    proj, hist = tmp_path / "p", tmp_path / "h"
    a = tmp_path / "a.xml"; a.write_text(XML)
    import_world(proj, a, history_dir=hist)
    assert load_manifest(proj).bounds == {"min": [-3.0, -2.0], "max": [3.0, 2.0]}
    b = tmp_path / "b.xml"; b.write_text(XML.replace("3 2", "5 5"))
    res = import_world(proj, b, history_dir=hist)
    assert "world.xml" in res["retired"] and any(hist.rglob("world.xml"))
    assert load_manifest(proj).bounds["max"] == [5.0, 5.0]


def test_new_blender_scene_retires_the_physics_model_built_from_the_old_one(tmp_path):
    proj, hist = tmp_path / "p", tmp_path / "h"
    proj.mkdir()
    (proj / "world.xml").write_text(XML)
    (proj / "scene.glb").write_bytes(b"glTF" + b"0" * 20)
    (proj / "world.json").write_text(json.dumps({"name": "keep", "description": "my arena"}))
    blend = tmp_path / "new.blend"; blend.write_bytes(b"BLENDER-v400" + b"0" * 20)
    res = import_world(proj, blend, history_dir=hist)
    assert set(res["retired"]) >= {"world.xml", "scene.glb"}
    assert detect_forms(proj) == {"blender": "scene.blend"}
    m = load_manifest(proj)
    assert m.description == "my arena" and m.dimension == "3d"


def test_bad_files_are_refused_with_a_reason(tmp_path):
    proj, hist = tmp_path / "p", tmp_path / "h"
    for name, data, word in [("x.xml", "<html/>", "MuJoCo"), ("x.blend", "hello", "Blender"), ("x.glb", "hello", "glTF"),
                             ("x.png", "hello", "PNG"), ("x.svg", "hello", "SVG"), ("x.txt", "hello", "not a world"),
                             ("x.gltf", "{}", ".glb"), ("e.png", "", "empty")]:
        f = tmp_path / name; f.write_text(data)
        with pytest.raises(WorldImportError, match=word):
            import_world(proj, f, history_dir=hist)
    assert not proj.exists() or not detect_forms(proj)


def test_ensure_manifest_describes_a_2d_only_project(tmp_path):
    _png(tmp_path / "world.png", 10, 10)
    m = ensure_manifest(tmp_path)
    assert m.dimension == "2d" and m.forms == {"raster2d": "world.png"}


def _agent_tools(tmp_path, ask):
    from types import SimpleNamespace
    from project import Project
    import workflows.main_agent as ma_mod

    class FakeTools:
        def __init__(self):
            self.found = {}

        def include(self, *collections):
            for c in collections:
                for fn, _desc in getattr(c, "_tools", []):
                    self.found[fn.__name__] = fn

    class FakeAgent:
        def __init__(self, **_):
            self.tools = FakeTools()
            self.system_prompt = ""

    ma_mod.Agent, saved = FakeAgent, ma_mod.Agent
    try:
        agent = ma_mod.MainAgent(Project(tmp_path / "p"), ask_user=ask)
    finally:
        ma_mod.Agent = saved
    return agent, agent.agent.tools.found["import_world"]


def test_import_world_tool_confirms_before_replacing(tmp_path):
    asked = []
    answers = iter(["No, keep the current world", "Yes, replace it"])

    def ask(q, options, default):
        asked.append(q)
        return next(answers)

    agent, tool = _agent_tools(tmp_path, ask)
    a = tmp_path / "a.xml"; a.write_text(XML)
    b = tmp_path / "b.xml"; b.write_text(XML.replace("3 2", "9 9"))
    assert "Imported" in tool(str(a)) and not asked                       # nothing to replace: no question
    assert "Not imported" in tool(str(b)) and "3 2" in (agent.project.dir / "world.xml").read_text()
    assert "Imported" in tool(str(b)) and "9 9" in (agent.project.dir / "world.xml").read_text()
    assert len(asked) == 2
    assert "Error" in tool(str(tmp_path / "missing.png")) and "Error" in tool(str(tmp_path / "x.txt"))


def test_import_world_tool_without_a_way_to_ask_never_replaces(tmp_path):
    agent, tool = _agent_tools(tmp_path, None)
    a = tmp_path / "a.xml"; a.write_text(XML)
    tool(str(a))
    b = tmp_path / "b.xml"; b.write_text(XML.replace("3 2", "9 9"))
    assert "Nothing was changed" in tool(str(b)) and "3 2" in (agent.project.dir / "world.xml").read_text()


def test_store_reports_a_world_in_every_form_with_a_real_primary_file(tmp_path):
    from project_store import ProjectStore
    store = ProjectStore(tmp_path / "store")
    cases = {
        "blend": ("scene.blend", b"BLENDER-x"),
        "glb": ("scene.glb", b"glTF" + b"0" * 8),
        "svg": ("world.svg", b"<svg viewBox='0 0 4 4'></svg>"),
        "xml": ("world.xml", XML.encode()),
    }
    for name, (fname, data) in cases.items():
        d = tmp_path / name
        d.mkdir()
        (d / fname).write_bytes(data)
        primary = store.primary_world_path(d)
        assert primary is not None and primary.name == fname and primary.is_file()
        assert store.scene_for(d) is not None
    both = tmp_path / "both"; both.mkdir()
    (both / "scene.blend").write_bytes(b"BLENDER-x"); (both / "world.xml").write_text(XML)
    assert store.primary_world_path(both).name == "world.xml"
    empty = tmp_path / "empty"; empty.mkdir()
    assert store.primary_world_path(empty) is None


def test_generate_world_2d_tool_makes_both_forms_confirms_a_replacement_and_keeps_history(tmp_path):
    asked = []
    answers = iter(["No, keep the current world", "Yes, replace it"])

    def ask(q, options, default):
        asked.append(q)
        return next(answers)

    ma_mod_agent, _ = _agent_tools(tmp_path, ask)
    tool = ma_mod_agent.agent.tools.found["generate_world_2d"]
    assert "Error" in tool(kind="castle")
    out = tool(kind="maze", seed=2, width_m=20, height_m=20)
    assert "maze" in out and not asked                                       # nothing to replace: no question
    proj = ma_mod_agent.project.dir
    from kernel.world_manifest import detect_forms, load_manifest
    assert set(detect_forms(proj)) == {"raster2d", "svg2d"} and load_manifest(proj).dimension == "2d"
    assert "Not generated" in tool(kind="rooms", seed=1)                    # user said no
    assert 'data-role="wall"' in (proj / "world.svg").read_text() and 'id="wall_' in (proj / "world.svg").read_text()
    assert "rooms" in tool(kind="rooms", seed=1)                            # user said yes
    assert load_manifest(proj).name == "rooms_1" and len(asked) == 2


def test_export_world_tool_returns_the_glb_or_the_reason(tmp_path):
    agent, _ = _agent_tools(tmp_path, None)
    tool = agent.agent.tools.found["export_world"]
    assert "Error" in tool() and "no world" in tool().lower()
    (agent.project.dir / "world.xml").write_text(XML)
    assert "scene.glb" in tool() and (agent.project.dir / "scene.glb").is_file()


def test_generate_world_from_place_builds_physics_and_map_and_never_swaps_the_place(tmp_path, monkeypatch):
    agent, _ = _agent_tools(tmp_path, None)
    tool = agent.agent.tools.found["generate_world_from_place"]
    assert "Error" in tool("demo", radius_m=50)                                      # radius out of range
    out = tool("demo", radius_m=1500)
    assert "Harbor Demo" in out
    from kernel.world_manifest import detect_forms, load_manifest
    proj = agent.project.dir
    assert set(detect_forms(proj)) == {"mjcf", "raster2d"} and load_manifest(proj).dimension == "3d"
    import mujoco
    assert mujoco.MjModel.from_xml_path(str(proj / "world.xml")).ngeom > 100
    out = tool("Nowhere Land at the end of the map")                                 # replacing needs a user; none here, nothing changes
    assert out.startswith("Error") and "confirmation" in out


def test_an_unknown_place_is_reported_not_replaced_by_the_demo_city(tmp_path):
    import pytest
    from kernel import city_world
    with pytest.raises(city_world.CityWorldError, match="Could not load"):
        city_world.build("zzzxq_nonexistent_osm_place_98765", 800, tmp_path / "o")
