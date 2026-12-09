"""Which electorates a study runs on: the project's own 2D world first, the kit's archetypes next, the user's own after that."""
from __future__ import annotations

import json

from kernel.world_electorate import Electorate, electorate_from_manifest, random_electorate

from .. import base

ORDER = ("world", "consensus", "polarized", "majority_minority", "fragmented", "diffuse")
DEFAULT_SEED = 7


def project_electorate(project) -> tuple[Electorate, str]:
    """The electorate in the project's own 2D world (read from its ``world.json``, as the other 2D workflow reads ``world.svg``), else a built-in country.
    Returns ``(electorate, note)``; the caller stores the electorate it used in the experiment's results so the run can be repeated."""
    why = "the project has no 2D world"
    try:
        from kernel.world_manifest import detect_forms, load_manifest
        forms = detect_forms(project.dir)
        if "svg2d" in forms or "raster2d" in forms:
            found = electorate_from_manifest(load_manifest(project.dir), name="world")
            if found is not None:
                found.label = "Your world"
                return found, "Ran on the electorate in the project's own 2D world."
            why = "the project's 2D world has no voting blocs (it is not an electorate)"
    except Exception as exc:                                             # an unreadable world file is not a reason to stop the study
        why = f"the project's world could not be read ({type(exc).__name__})"
    el = random_electorate(DEFAULT_SEED)
    el.name, el.label = "world", "Built-in country"
    return el, f"Ran on a built-in country because {why}. Make your own with generate_world_2d(kind='electorate')."


def archetypes(project=None) -> tuple[dict[str, Electorate], list[str]]:
    """Every named society: the kit's, then the user's own ``electorates.json`` (which overrides by name). Returns ``(societies, notes)``."""
    kit = base.get("voting")
    notes = []
    out: dict[str, Electorate] = {}
    bundled, _ = kit.preset(None, "electorates")
    mine, note = kit.preset(project, "electorates", use_bundled=False)
    if note:
        notes.append(note)
    for source in (bundled, mine):
        for key, spec in (source.get("societies") or {}).items():
            try:
                out[key] = Electorate.from_dict(spec, name=key)
                if not out[key].label:
                    out[key].label = key.replace("_", " ").capitalize()
            except (KeyError, ValueError, TypeError) as exc:
                notes.append(f"society '{key}' in electorates.json was skipped: {exc}")
    return out, notes
