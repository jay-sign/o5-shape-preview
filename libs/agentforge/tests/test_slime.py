import json
import shutil
import subprocess

import numpy as np
import pytest

from agentforge.evolve.slime import engine as E
from agentforge.evolve.slime import evolve_slimes
from agentforge.evolve.slime.page import WEB, build_payload, build_slime_page


@pytest.fixture(scope="module")
def course():
    return E.build_sdf(E.make_course())


def test_engine_is_deterministic_and_moves(course):
    rng = np.random.default_rng(1)
    gs = [E.random_genome(rng) for _ in range(12)]
    a = [E.simulate(g, course)["progress"] for g in gs]
    b = [E.simulate(g, course)["progress"] for g in gs]
    assert a == b and max(a) > 0.2


def test_evolution_improves_and_page_builds(tmp_path, course):
    s = evolve_slimes(generations=12, population=24, seed=2, course=course, workers=1)
    assert len(s.generations) == 12
    assert s.generations[-1]["record"] >= s.generations[0]["record"]
    p = build_payload(s)
    assert len(p["gens"]) == 12 and all(str(i) in p["creatures"] for g in p["gens"] for i in g["ids"])
    out = build_slime_page(s, tmp_path / "s.html")
    html = out.read_text()
    assert "/*APP*/" not in html and "SlimeSim" in html


@pytest.mark.skipif(shutil.which("node") is None, reason="node not installed")
def test_js_port_matches_c_bit_for_bit(tmp_path, course):
    rng = np.random.default_rng(5)
    g = max([E.random_genome(rng) for _ in range(20)], key=lambda q: E.simulate(q, course)["progress"])
    t, ph = E.expand(g)
    P = E.phys_array(course, FREQ=E.FREQS[g["freq"]], AMP=g["amp"])
    ref = E.simulate(g, course)["progress"]
    spec = dict(dims=[E.GX, E.GY, E.GZ], t=t.ravel().tolist(), ph=ph.ravel().tolist(), amp=g["amp"], hz=E.FREQS[g["freq"]])
    data = dict(spec=spec, P={k: float(v) for k, v in zip(E.PKEYS, P)}, table=E.TABLE, sdf=course.sdf.ravel().tolist())
    (tmp_path / "d.json").write_text(json.dumps(data))
    js = f"""const {{SlimeSim}}=require({json.dumps(str(WEB / 'slime_sim.js'))});const d=JSON.parse(require('fs').readFileSync({json.dumps(str(tmp_path / 'd.json'))}));
const s=SlimeSim(d.spec,d.P,d.table,Int16Array.from(d.sdf));while(!s.done)s.step();console.log(JSON.stringify(s.best-s.cs0));"""
    out = subprocess.check_output(["node", "-e", js], text=True)
    assert abs(float(out) - ref) < 1e-9
