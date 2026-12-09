"""Build the interactive Election Lab: one self-contained HTML page (fonts, rules and data inlined, no network)."""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np

from . import systems as S
from .explain import Showcase

HERE = Path(__file__).parent


def _fonts() -> str:
    try:
        import libs_path  # noqa: F401
        from o5_studio import fonts
        return "".join(f"@font-face{{font-family:Figtree;font-weight:{w};font-display:swap;src:url(data:font/woff2;base64,{fonts.woff_b64('Figtree', w)}) format('woff2')}}" for w in (500, 600, 700))
    except Exception:
        return ""


def build(sc: Showcase, study_numbers: dict | None = None, kicker: str = "o5 Shape  ·  voting systems", level: float = 0.25) -> str:
    """``study_numbers``: ``{system: (honest VSE, tactical VSE)}`` from the study, shown on each card next to the live number; ``level`` is the tactical share the second number was measured at."""
    el = sc.el
    rng = np.random.default_rng(11)
    data = {
        "W": el.width, "H": el.height, "hl": int(round(level * 100)),
        "blocs": [{"name": b.name, "share": float(s), "mu": list(b.mu), "sigma": list(b.sigma), "rho": b.rho} for b, s in zip(el.blocs, el.arrays()[0])],
        "voters": np.round(sc.voters, 2).tolist(), "u": np.round(rng.random(len(sc.voters)), 4).tolist(),
        "tb": np.round(rng.random(9), 6).tolist(), "cands": np.round(sc.cands, 2).tolist(),
        "study": {k: [round(v[0], 4), round(v[1], 4)] for k, v in (study_numbers or {}).items()} or None,
    }
    html = (HERE / "lab.html").read_text(encoding="utf-8")
    return (html.replace("/*FONT*/", _fonts()).replace("/*KICKER*/", kicker)
            .replace("/*CORE*/", (HERE / "lab_core.js").read_text(encoding="utf-8")).replace("/*DATA*/", json.dumps(data, separators=(",", ":"))))
