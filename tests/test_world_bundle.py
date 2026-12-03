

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


def test_2d_world_pins_artwork_and_detects_tampering(tmp_path):
    from kernel import world_bundle as wb
    from kernel.world_forms import pinned
    proj, exp = tmp_path / "p", tmp_path / "p" / "experiments" / "e"
    exp.mkdir(parents=True)
    (proj / "world.json").write_text('{"dimension":"2d"}')
    (proj / "world.png").write_bytes(b"original raster")
    (proj / "world.svg").write_text('<svg xmlns="http://www.w3.org/2000/svg"/>')
    raster = pinned(exp, proj, "raster2d")
    vector = pinned(exp, proj, "svg2d")
    assert raster.read_bytes() == b"original raster"
    assert vector.read_text().startswith("<svg")
    assert not wb.verify_world(exp)
    (proj / "world.png").write_bytes(b"later world")
    assert raster.read_bytes() == b"original raster"
    wb._writable(raster)
    raster.write_bytes(b"tampered")
    assert "modified: world.png" in wb.verify_world(exp)
