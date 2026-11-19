

def test_world_without_xml_is_not_pinned_and_is_repinned_later(tmp_path):
    from kernel import world_bundle as wb
    proj, exp = tmp_path / "p", tmp_path / "p" / "experiments" / "e"
    proj.mkdir(); exp.mkdir(parents=True)
    (proj / "scene.blend").write_bytes(b"blend")
    assert wb.snapshot_world(proj, exp) is None and not wb.has_project_world(proj)
    assert wb.world_xml(exp, proj) is None
    (proj / "world.xml").write_text("<mujoco/>")
    assert wb.has_project_world(proj)
    assert wb.world_xml(exp, proj).name == "world.xml"
