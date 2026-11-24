"""Kit references: the user's own files come first and change what the kit does."""
import json

import pytest

from project import Project
from workflows.base import WorkflowContext


@pytest.fixture(autouse=True)
def _restore_tool_scope():
    from tools.tool_scope import tool_scope
    saved = {k: v for k, v in vars(tool_scope).items() if k.startswith("_default_")}
    bound = {n: getattr(tool_scope, n).get() for n in dir(tool_scope) if n.startswith("_bound_")}
    yield
    for k, v in saved.items():
        setattr(tool_scope, k, v)
    for n, v in bound.items():
        getattr(tool_scope, n).set(v)


def _ctx(tmp_path):
    return WorkflowContext(project=Project(tmp_path / "p"), experiment=None, reporter=None, cancel_token=lambda: False)


def test_every_filming_kit_ships_a_film_preset():
    import kits.chain_reaction, kits.creature_morphology, kits.impact, kits.robot  # noqa: F401
    from kits.base import get
    for name in ("chain_reaction", "creature_morphology", "impact", "robot"):
        data, note = get(name).preset(None, "film")
        assert data["cam_distance"] > 0 and data["max_frames_fast"] > 0 and not note, name


def test_users_reference_wins_and_listing_puts_it_first(tmp_path):
    import kits.impact
    from kits.base import get
    pr = Project(tmp_path / "p")
    (pr.references_dir).mkdir(parents=True, exist_ok=True)
    (pr.references_dir / "film.json").write_text(json.dumps({"cam_distance": 9.0}))
    kit = get("impact")
    assert kit.preset(pr, "film")[0] == {"cam_distance": 9.0}
    refs = kit.references(pr)
    assert refs[0]["source"] == "project" and any(r["source"] == "kit" for r in refs)


def test_unreadable_user_reference_is_reported_and_the_kits_own_is_used(tmp_path):
    import kits.impact
    from kits.base import get
    pr = Project(tmp_path / "p")
    pr.references_dir.mkdir(parents=True, exist_ok=True)
    (pr.references_dir / "film.json").write_text("{not json")
    data, note = get("impact").preset(pr, "film")
    assert data["cam_distance"] == 5.0 and "film.json" in note and "project" in note


def test_film_framing_comes_from_the_preset(tmp_path, monkeypatch):
    import shape_tools.film as film
    from workflows._lab import Session
    seen = {}

    def fake_bpy(code, cwd=None, timeout=0):
        seen["code"] = code
        return {"ok": False, "error": "stub"}
    monkeypatch.setattr(film, "run_bpy", fake_bpy)
    s = Session(_ctx(tmp_path), "t")
    pr = s.ctx.project
    pr.references_dir.mkdir(parents=True, exist_ok=True)
    (pr.references_dir / "film.json").write_text(json.dumps({"cam_distance": 7.5, "orbit_deg": 80, "max_frames_fast": 33}))
    monkeypatch.setattr(film, "save_trajectory", lambda traj, d: str(d / "manifest.json"))
    film.film_trajectory(s, {}, kit="impact", draft=False)
    assert "'cam_distance': 7.5" in seen["code"] and "'orbit_deg': 80.0" in seen["code"] and "'max_frames': 33" in seen["code"]
    film.film_trajectory(s, {}, kit="impact", draft=False, cam_distance=2.0, max_frames=10)       # an explicit argument still wins
    assert "'cam_distance': 2.0" in seen["code"] and "'max_frames': 10" in seen["code"]


def test_custom_robot_arena_from_the_users_reference(tmp_path, monkeypatch):
    import shape_tools.film as film
    monkeypatch.setattr(film, "film_trajectory", lambda *a, **k: {"ok": False, "error": "skipped in test"})
    from workflows.robot_course import RobotCourseWorkflow
    ctx = _ctx(tmp_path)
    ctx.project.references_dir.mkdir(parents=True, exist_ok=True)
    spec = {"waypoints": [[3, 0], [6, 1]], "blocks": [{"pos": [2, 2.5], "size": [0.3, 0.3, 0.4]}], "rocks": [{"pos": [4, -2], "size": [0.3, 0.3, 0.2]}]}
    (ctx.project.references_dir / "arena_mine.json").write_text(json.dumps(spec))
    r = RobotCourseWorkflow().run(ctx, course="mine", seconds=8)
    assert "course" in r and r.get("course") == "mine" and "Blender render failed" in r["summary"]
    (ctx.project.references_dir / "arena_bad.json").write_text(json.dumps({"waypoints": [[1, 0]], "blocks": [{"pos": [1, 1], "size": [99, 1, 1]}]}))
    bad = RobotCourseWorkflow().run(ctx, course="bad")
    assert not bad["success"] and "block 1 size" in bad["summary"]
    none = RobotCourseWorkflow().run(ctx, course="ghost")
    assert not none["success"] and "arena_<name>.json" in none["summary"] and "mine" in none["summary"]


def test_custom_arena_is_validated_with_messages_that_name_the_entry():
    from kits.robot.course import custom_arena
    for spec, word in [({}, "waypoints"), ({"waypoints": [[1]]}, "waypoint 1"), ({"waypoints": [[1, 0]], "tolerance": 99}, "tolerance"),
                       ({"waypoints": [[1, 0]], "rocks": [{"pos": [1, 1], "size": [0, 1, 1]}]}, "rock 1 size")]:
        with pytest.raises(ValueError, match=word):
            custom_arena(spec)
    a = custom_arena({"waypoints": [[2, 0]]})
    assert a["wps"] == [(2.0, 0.0)] and a["tol"] == [1.2]


def test_users_own_planets_extend_the_alien_kit(tmp_path):
    from kits import alien
    from workflows.alien_life import AlienLifeWorkflow
    ctx = _ctx(tmp_path)
    ctx.project.references_dir.mkdir(parents=True, exist_ok=True)
    mine = {"my_moon": {"gravity": 1.6, "light": 0.5, "temperature": -20, "ocean": 0.1, "hazard": 0.1},
            "half_done": {"gravity": 5}}
    (ctx.project.references_dir / "planets.json").write_text(json.dumps(mine))
    planets, note = alien.planets(ctx.project)
    assert "my_moon" in planets and "mars" in planets and "half_done" not in planets and "half_done" in note
    r = AlienLifeWorkflow().run(ctx, planet="my_moon", steps=1000, seeds=1)
    assert r["success"], r
    assert "my_moon" in r["summary"]
    bad = AlienLifeWorkflow().run(_ctx(tmp_path / "other"), planet="my_moon")
    assert not bad["success"] and "my_moon" not in bad["summary"].split("one of")[-1]


def test_users_own_robot_body_is_used_when_valid_and_refused_with_the_reason_when_not(tmp_path):
    import mujoco
    from kits.robot.humanoid import JOINTS, custom_body, humanoid_xml
    from project import Project
    proj = Project(tmp_path / "p")
    proj.references_dir.mkdir(parents=True, exist_ok=True)
    assert custom_body(proj) == ("", "")                                     # nothing supplied: the bundled humanoid
    f = proj.references_dir / "humanoid_body.xml"
    f.write_text("<body name='pelvis' pos='0 0 1.0'><freejoint name='root'/><site name='head_cam' size='.01'/></body>")
    body, note = custom_body(proj)
    assert not body and "lacks joints" in note and JOINTS[0] in note
    f.write_text("<oops")
    assert "not valid XML" in custom_body(proj)[1]
    f.write_text("<body name='pelvis'><freejoint name='root'/></body>")
    assert "head_cam" in custom_body(proj)[1]
    # a complete body: every joint present
    joints = "".join(f"<body name='b{i}' pos='0 0 -.1'><joint name='{j}' axis='0 1 0' range='-1 1'/><geom type='sphere' size='.03' mass='.5'/>" for i, j in enumerate(JOINTS))
    f.write_text(f"<body name='pelvis' pos='0 0 1.0'><freejoint name='root'/><geom type='sphere' size='.1' mass='5'/><site name='head_cam' pos='0 0 .2' size='.01'/>{joints}{'</body>' * len(JOINTS)}</body>")
    body, note = custom_body(proj)
    assert body and "Using your robot" in note
    m = mujoco.MjModel.from_xml_string(humanoid_xml("<geom type='plane' size='5 5 .1'/>", start_xy=(2, 3), body_xml=body))
    assert m.nu == len(JOINTS) and abs(m.body("pelvis").pos[0] - 2) < 1e-9
