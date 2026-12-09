"""Write a creature-evolution study as one self-contained 3D page (three.js is bundled, so it works offline)."""
from __future__ import annotations

import base64
import gzip
import json
from pathlib import Path

import numpy as np

from .creatures import CreatureStudy, SPECIES_NAMES

WEB = Path(__file__).resolve().parent.parent / "web"


def _b64(raw: bytes) -> str:
    return base64.b64encode(gzip.compress(raw, 6)).decode("ascii")


def build_payload(study: CreatureStudy) -> dict:
    c = study.course
    order = sorted(study.replays)
    pos_parts, quat_parts, meta = [], [], {}
    po = qo = 0
    for cid in order:
        rec = study.replays[cid]
        nb = study.shapes[cid]["nb"]
        nf = len(rec)
        p = rec[:, : nb * 3].reshape(nf, nb, 3)
        q = rec[:, nb * 3:].reshape(nf, nb, 4)
        pu = np.clip(np.round((p + 4.0) * 1000.0), 0, 65535).astype(np.uint16)
        qi = np.clip(np.round(q * 32767.0), -32767, 32767).astype(np.int16)
        pos_parts.append(pu.ravel())
        quat_parts.append(qi.ravel())
        cr = study.creatures[cid]
        sh = study.shapes[cid]
        meta[str(cid)] = dict(p=cr["parent"], g=cr["gen"], s=cr["species"], f=round(cr["fitness"], 3), x=round(cr["progress"], 3), fin=bool(cr["finished"]),
                              alive=bool(cr["alive"]), nb=nb, nf=nf, po=po, qo=qo, geoms=sh["geoms"], head=sh["head"], rest=sh["rest"], legs=len(cr["genome"]["legs"]),
                              segs=len(cr["genome"]["seg"]))
        po += pu.size
        qo += qi.size
    pos = np.concatenate(pos_parts) if pos_parts else np.zeros(0, np.uint16)
    quat = np.concatenate(quat_parts) if quat_parts else np.zeros(0, np.int16)
    blob = pos.tobytes() + quat.tobytes()
    hmm = np.clip(np.round(c.h * 1000.0), -32000, 32000).astype(np.int16)
    gens = [dict(ids=[i for i in g["ids"][: study.params["top_k"]]], best=round(g["best"], 3), mean=round(g["mean"], 3), record=round(g["record"], 3),
                 species=g["species"], progress=[round(v, 2) for v in g["progress"][:12]]) for g in study.generations]
    return dict(course=dict(length=c.length, dx=c.dx, finish=c.finish, zones=[[n, round(a, 3), round(b, 3)] for n, a, b in c.zones], h=_b64(hmm.tobytes())),
                params=dict(study.params), species=list(SPECIES_NAMES), fps=study.record_fps, gens=gens, creatures=meta, order=order,
                pack=dict(data=_b64(blob), npos=int(pos.size)), champion=int(study.champion))


def build_creature_page(study: CreatureStudy, path, title: str = "Evolution") -> Path:
    payload = build_payload(study)
    html = (WEB / "creature_evolution.html").read_text(encoding="utf-8")
    parts = {"/*TITLE*/": title, "/*CSS*/": (WEB / "creature_evolution.css").read_text(encoding="utf-8"), "/*THREE*/": (WEB / "three.min.js").read_text(encoding="utf-8"),
             "/*APP*/": (WEB / "creature_evolution.js").read_text(encoding="utf-8"),
             "/*PAYLOAD*/": json.dumps(payload, separators=(",", ":")).replace("</", "<\\/")}
    for k in ("/*TITLE*/", "/*CSS*/", "/*PAYLOAD*/", "/*THREE*/", "/*APP*/"):
        a, b = html.split(k, 1)
        html = a + parts[k] + b
    path = Path(path)
    path.write_text(html, encoding="utf-8")
    return path
