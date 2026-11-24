"""The commitments in design.md that must not silently disappear."""
import importlib
import pkgutil

import kits

ANCHORS = {"world_generation": "generate_world", "experiment_simulation": "run_experiment", "blender_visual_physics": "run_visual_physics"}


def test_the_three_anchor_workflows_stay_registered():
    from workflows.registry import default_registry
    have = {w.id: w.tool_name for w in default_registry().all()}
    for wid, tool in ANCHORS.items():
        assert have.get(wid) == tool, f"anchor workflow {wid} must stay registered as {tool}"


def test_every_kit_has_a_playbook_a_check_and_search_tags():
    for m in pkgutil.iter_modules(kits.__path__):
        if m.ispkg:
            importlib.import_module(f"kits.{m.name}")
    for k in kits.base.all_kits():
        assert len(k.playbook().strip()) > 80, f"kit {k.name} needs a playbook"
        assert callable(k.check) and k.tags, f"kit {k.name} needs a check and tags"


def test_main_prompt_mentions_each_anchor_tool():
    from workflows.main_agent import _load_prompt_template
    # the workflow list is generated; the fixed text must still route to the open experiment and the world promotion rule
    t = _load_prompt_template()
    assert "run_experiment" in t and "promote_world" in t and "{workflows}" in t


def test_every_kit_names_its_references_and_filming_kits_ship_a_film_preset():
    for m in pkgutil.iter_modules(kits.__path__):
        if m.ispkg:
            importlib.import_module(f"kits.{m.name}")
    filming = {"chain_reaction", "creature_morphology", "impact", "robot"}
    for k in kits.base.all_kits():
        assert "reference" in k.playbook().lower(), f"kit {k.name}: the playbook must say where its references live"
        if k.name in filming:
            data, note = k.preset(None, "film")
            assert data.get("cam_distance") and not note, f"kit {k.name} films, so it needs references/film.json"
        assert isinstance(k.references(None), list)


def test_a_missing_sign_in_is_reported_in_plain_words_not_as_a_folder_path():
    import server
    msg = server._user_message(ValueError("No valid credentials found in /opt/app/ai/.credentials/antigravity"))
    assert "not signed in" in msg and "/opt" not in msg
    assert server._user_message(RuntimeError("solver blew up")) == "solver blew up"
