"""Write a slime study as one self-contained 3D page. Only genomes ship: the page re-runs the physics (bit-identical to the C engine) in web workers."""
from __future__ import annotations

import base64
import gzip
import json
from pathlib import Path

import numpy as np

from . import engine as E
from .evolve import SlimeStudy

WEB = Path(__file__).resolve().parents[2] / "web"


def _b64(raw: bytes) -> str:
    return base64.b64encode(gzip.compress(raw, 9)).decode("ascii")


def build_payload(study: SlimeStudy) -> dict:
    c = study.course
    meta = {}
    for cid, cr in study.creatures.items():
        t, ph = E.expand(cr["genome"])
        meta[str(cid)] = dict(p=cr["parent"], g=cr["gen"], s=cr["species"], f=round(cr["fitness"], 3), x=round(cr["progress"], 3), fin=bool(cr["finished"]),
                              cells=cr["cells"], t=t.ravel().astype(int).tolist(), ph=ph.ravel().astype(int).tolist(), amp=round(cr["genome"]["amp"], 6),
                              hz=E.FREQS[cr["genome"]["freq"]])
    gens = [dict(ids=g["ids"], best=round(g["best"], 3), mean=round(g["mean"], 3), record=round(g["record"], 3), species=g["species"],
                 progress=[round(v, 3) for v in g["progress"]]) for g in study.generations]
    hmm = np.clip(np.round(c.h * 1000.0), -32000, 32000).astype(np.int16)
    P = E.phys_array(c)
    phys = {k: float(v) for k, v in zip(E.PKEYS, P)}
    return dict(phys=phys, table=E.TABLE, dims=[E.GX, E.GY, E.GZ], start=round(E.PHYS["X0"] + 0.2, 3), species=list(E.SPECIES_NAMES),
                course=dict(length=c.length, dx=c.dx, finish=c.finish, zones=[[n, a, b] for n, a, b in c.zones], h=_b64(hmm.tobytes())),
                sdf=_b64(c.sdf.astype(np.int16).tobytes()), gens=gens, creatures=meta, champion=int(study.champion), rec=E.PHYS["REC"])


def build_slime_page(study: SlimeStudy, path, title: str = "Slime") -> Path:
    payload = build_payload(study)
    html = (WEB / "slime_evolution.html").read_text(encoding="utf-8")
    parts = {"/*TITLE*/": title, "/*CSS*/": (WEB / "slime_evolution.css").read_text(encoding="utf-8"), "/*THREE*/": (WEB / "three.min.js").read_text(encoding="utf-8"),
             "/*SIM*/": (WEB / "slime_sim.js").read_text(encoding="utf-8"), "/*APP*/": (WEB / "slime_evolution.js").read_text(encoding="utf-8"),
             "/*PAYLOAD*/": json.dumps(payload, separators=(",", ":")).replace("</", "<\\/")}
    for k in ("/*TITLE*/", "/*CSS*/", "/*PAYLOAD*/", "/*THREE*/", "/*SIM*/", "/*APP*/"):
        a, b = html.split(k, 1)
        html = a + parts[k] + b
    path = Path(path)
    path.write_text(html, encoding="utf-8")
    return path
