"""Stadium Night: the event engine, the page exporter and the real-venue loader."""
import base64
import gzip
import json
import math
import shutil
import subprocess
from pathlib import Path

import numpy as np
import pytest

from cityflow import geo
from cityflow.event import PLANS, make_stadium_district, run_event, stadium_of
from cityflow.model import City
from cityflow.site import stadium_from_elements
from cityflow.stadium_page import WEB, build_payload, build_stadium_page


@pytest.fixture(scope="module")
def study():
    return run_event(make_stadium_district(), plans=["baseline", "staged", "shuttle"], attendance=9000, duration=2100.0, warmup=180.0)


def test_every_plan_clears_people_and_shuttles_help(study):
    base, shuttle = study.runs["baseline"].metrics, study.runs["shuttle"].metrics
    assert base["people"] > 8000 and base["cars"] > 500
    assert 0 < base["clear50_min"] < base["clear90_min"] <= base["clear98_min"]
    assert shuttle["clear90_min"] < base["clear90_min"]
    assert study.best in study.runs


def test_series_cover_the_run_and_cleared_is_monotone(study):
    for run in study.runs.values():
        s = run.series
        assert len(s["t"]) == len(s["queue"]) == len(s["cleared"])
        assert np.all(np.diff(s["cleared"]) >= -1e-9) and s["cleared"][-1] > 0.8


def _unpack(o):
    raw = gzip.decompress(base64.b64decode(o["data"]))
    out = {}
    for k, (dt, off, n) in o["head"].items():
        out[k] = np.frombuffer(raw, dtype=np.dtype(dt), count=n, offset=off)
    return out


def test_payload_roundtrips_and_trajectories_stay_on_their_routes(study):
    p = build_payload(study)
    assert set(p["plans"]) == set(study.runs) and p["best"] == study.best
    pk = _unpack(p["plan_packs"]["baseline"][0])
    nf, t_off, deltas = pk["nf"], pk["t_off"], pk["deltas"]
    assert len(deltas) == int(t_off[-1]) and len(pk["dlane"]) == len(deltas)
    n = int(np.argmax(nf))
    s = np.cumsum(deltas[t_off[n]:t_off[n + 1]].astype(float)) * p["delta_unit"]
    assert np.all(np.diff(s) >= 0)
    r = int(pk["v_route"][n])
    assert s[-1] <= float(pk["r_len"][r]) + 2.0              # never beyond the end of its route
    segs = _unpack(p["seg_pack"])
    assert int(segs["sn"].sum()) * 2 == len(segs["sxy"])


def test_page_is_self_contained_and_script_parses(study, tmp_path):
    out = build_stadium_page(study, tmp_path / "s.html")
    html = out.read_text(encoding="utf-8")
    assert "<canvas" in html and 'id="payload"' in html and "THREE" in html
    assert "/*APP*/" not in html and "/*PAYLOAD*/" not in html and "http://" not in html.replace("http://www.w3.org", "")
    node = shutil.which("node")
    if node:
        r = subprocess.run([node, "--check", str(WEB / "stadium_night.js")], capture_output=True, text=True)
        assert r.returncode == 0, r.stderr


def test_real_venue_is_read_from_overpass_elements():
    city = City.synthetic(seed=3)
    lat, lon = 26.89, 75.80
    pr = geo.Projection(lat, lon)

    def ll(x, y):
        la, lo = pr.inverse(x, y)
        return dict(lat=float(la), lon=float(lo))
    ang = np.linspace(0, 2 * math.pi, 40, endpoint=False)
    els = [dict(type="way", id=1, tags=dict(leisure="stadium", name="Test Stadium", capacity="30000"), geometry=[ll(130 * math.cos(a), 95 * math.sin(a)) for a in ang]),
           dict(type="way", id=2, tags=dict(amenity="parking", capacity="900"), geometry=[ll(300, 100), ll(400, 100), ll(400, 170), ll(300, 170), ll(300, 100)]),
           dict(type="node", id=3, tags=dict(railway="station", name="Test Metro"), **ll(-600, -200))]
    st = stadium_from_elements(city, els, lat, lon)
    assert st.name == "Test Stadium" and st.capacity == 30000 and len(st.outline) == 56
    assert any(t["name"] == "Test Metro" for t in st.transit) and any(t["kind"] == "bus" for t in st.transit)
    assert abs(sum(l["share"] for l in st.lots) - 1.0) < 1e-6 and len(st.gates) == 5
    assert "car parks assumed" in st.source                  # one real car park only, the rest are assumed and said so


def test_missing_stadium_falls_back_to_an_oval_and_says_so():
    st = stadium_from_elements(City.synthetic(seed=3), [], 26.89, 75.80)
    assert "oval" in st.source and st.capacity == 30000
