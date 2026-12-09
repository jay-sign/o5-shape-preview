"""Everything the village presentation page needs: evaluation on held-out villages, replays, paintings, and the page itself.

    from evolab.village.present import build
    build("village_many.pkl", "village_one.pkl", "village.html")
"""
from __future__ import annotations

import base64, io, json, os, pickle
import numpy as np

from .art import render_base
from .gen import generate
from .quest import quest, run_village, to_world, village_experiment

TEST_SEEDS = [8_000_000 + i for i in range(40)]      # held out from training and from checkpoint selection
STRESS_SEEDS = [7_000_000 + i for i in range(12)]    # bigger than anything seen in training
VAL_SEEDS = [9_000_000 + i for i in range(8)]        # used only to pick a checkpoint
NAMES = ["Alder", "Brook", "Cobble", "Dunmore", "Elm", "Fennel", "Garth", "Hollow", "Ivy", "Juniper", "Kettle", "Larch", "Mill",
         "Nettle", "Oat", "Pebble", "Quill", "Rook", "Sorrel", "Thistle", "Under", "Vale", "Willow", "Yarrow"]
SUFFIX = ["wick", "ford", "mere", "stead", "bury", "holm", "combe", "thorpe", "field", "dale", "ham", "worth"]


def village_name(seed: int) -> str:
    r = np.random.default_rng(seed)
    return NAMES[int(r.integers(len(NAMES)))] + SUFFIX[int(r.integers(len(SUFFIX)))]


def district_names(seed: int, n: int) -> list:
    r = np.random.default_rng(seed + 5)
    pre = ["Upper", "Lower", "Old", "North", "East", "West", "Mill", "Church", "Market", "Ferry", "Hill", "Green", "Reed", "Stone"]
    post = ["Row", "Green", "Lane", "End", "Cross", "Yard", "Hythe", "Rise", "Steading", "Quay", "Meadow"]
    out = []
    while len(out) < n:
        s = f"{pre[int(r.integers(len(pre)))]} {post[int(r.integers(len(post)))]}"
        if s not in out: out.append(s)
    out[-1] = "Festival Green"
    return out


def pick_champion(pkl: dict) -> tuple:
    """Checkpoint with the best score on the validation villages (the test villages are never consulted)."""
    log = pkl["log"]
    vd = np.asarray(log["val_done"]); vg = np.asarray(log["val_gen"])
    vp = np.asarray(log["val_prog"])
    score = vd + 10 * vp
    i = int(np.argmax(score))
    return int(vg[i]), log["champions"][int(vg[i])]


def load_exp(pkl: dict):
    return village_experiment(0, hidden=pkl["hidden"], agents=pkl["agents"], steps=pkl["steps"])


def evaluate(exp, genome, seeds, size=(72, 48), districts=None, agents=40, steps=None):
    """Finish rate, progress, and how far into the village agents get, on villages ``seeds``."""
    per, reached = [], []
    for s in seeds:
        V = generate(s, size, districts)
        w = to_world(V, agents)
        sim, r = run_village(exp, np.repeat(genome[None], agents, 0), w, steps)
        q = quest(sim)
        crosses = np.array([i for i, st in enumerate(V.stages) if st["kind"] == "cross"])
        d = 1 + (q.stage[:sim.n, None] > crosses[None, :]).sum(1) if len(crosses) else np.ones(sim.n)
        reached.append([float((d >= k).mean()) for k in range(1, 7)] + [float(q.done[:sim.n].mean())])
        per.append(dict(seed=int(s), done=r["done"], progress=r["progress"], stages=r["stages"], districts=V.n_districts))
    return dict(per=per, done=float(np.mean([p["done"] for p in per])), progress=float(np.mean([p["progress"] for p in per])),
                solved=float(np.mean([p["done"] > 0 for p in per])), reached=np.mean(reached, 0).tolist())


def record(exp, genome, V, agents=24, steps=900):
    """Per-step positions, stages and alive flags for ``agents`` travellers in village ``V``."""
    w = to_world(V, agents, retire=False)
    sim = exp._sim([(w.species_list[0], np.repeat(genome[None], agents, 0))], steps, world=w)
    q = quest(sim)
    X, Y, S, A = [], [], [], []
    while sim.t < sim.max_steps:
        sim.step()
        n = sim.n
        X.append(np.round(sim.x[:n] * 10).astype(np.int16)); Y.append(np.round(sim.y[:n] * 10).astype(np.int16))
        S.append(q.stage[:n].astype(np.int8)); A.append(sim.alive[:n].astype(np.int8))
        if not sim.alive[:n].any() or q.done[:n].all(): break
    X, Y, S, A = (np.stack(a, 1) for a in (X, Y, S, A))              # (agent, step)
    done_t = q.done_t[:sim.n]
    return dict(x=X.tolist(), y=Y.tolist(), stage=S.tolist(), alive=A.tolist(), done=[bool(d) for d in q.done[:sim.n]],
                done_t=[int(t) for t in done_t], steps=int(X.shape[1]), finished=float(q.done[:sim.n].mean()),
                progress=float(q.best[:sim.n].mean() / q.S))


def _webp(img, quality=80) -> str:
    b = io.BytesIO(); img.save(b, "WEBP", quality=quality, method=6)
    return "data:image/webp;base64," + base64.b64encode(b.getvalue()).decode()


def village_json(V, rec=None, images=True, cell=13) -> dict:
    mask = np.packbits(np.isin(V.kind, (2, 4)).ravel())
    d = dict(seed=V.seed, name=village_name(V.seed), W=V.W, H=V.H, start=list(V.start), target=list(V.target), wind=V.wind,
             districts=[dict(rect=list(r), name=n) for r, n in zip(V.districts, district_names(V.seed, len(V.districts)))],
             barriers=[dict(kind=b["kind"], cells=[list(c) for c in b["cells"]], axis=b["axis"], index=b["index"],
                            access=list(b["access"]), landing=list(b["landing"])) for b in V.barriers],
             stages=[dict(kind=s["kind"], cell=list(s["cell"]), barrier=s["barrier"], part=s["part"], label=s["label"]) for s in V.stages],
             carts=[dict(path=[list(p) for p in c["path"]], period=c["period"], phase=c["phase"], kind=c["kind"]) for c in V.carts],
             houses=[dict(x=h["x"], y=h["y"], w=h["w"], h=h["h"], wm=bool(h.get("windmill"))) for h in V.houses],
             lamps=[[dc["x"], dc["y"]] for dc in V.decor if dc["type"] in ("lamp", "workshop", "gatehouse")],
             water=base64.b64encode(mask.tobytes()).decode(), houses_n=len(V.houses), trees_n=len(V.trees))
    if images:
        d["day"] = _webp(render_base(V, "day", cell)); d["dusk"] = _webp(render_base(V, "dusk", cell))
    if rec is not None: d["replay"] = rec
    return d


def build(many_pkl, one_pkl, out_html, template=None, replays=None, verbose=True):
    """Evaluate, record, paint and write the page. Returns the data dict that went into it."""
    pm, po = pickle.load(open(many_pkl, "rb")), pickle.load(open(one_pkl, "rb"))
    exp = load_exp(pm)
    gm, cm = pick_champion(pm)
    go, co = pick_champion(po)
    rng = np.random.default_rng(0)
    base = exp.spec.random_genomes(40, rng)
    say = (lambda *a: print(*a, flush=True)) if verbose else (lambda *a: None)
    say(f"champions: many gen {gm}, one gen {go}")
    res = {}
    for tag, size, dist, seeds in (("test", (72, 48), None, TEST_SEEDS), ("stress", (96, 56), 5, STRESS_SEEDS)):
        res[tag] = {}
        for name, g in (("many", cm), ("one", co)):
            res[tag][name] = evaluate(exp, g, seeds, size, dist)
            say(tag, name, f"done {res[tag][name]['done']*100:.1f}%  progress {res[tag][name]['progress']:.2f}")
        # untrained: 40 different random brains per village, same agent count
        per = []
        for s in seeds:
            V = generate(s, size, dist); w = to_world(V, 40)
            sim, r = run_village(exp, exp.spec.random_genomes(40, rng), w)
            per.append(dict(seed=int(s), done=r["done"], progress=r["progress"], stages=r["stages"], districts=V.n_districts))
        res[tag]["random"] = dict(per=per, done=float(np.mean([p["done"] for p in per])), progress=float(np.mean([p["progress"] for p in per])),
                                  solved=float(np.mean([p["done"] > 0 for p in per])))
        say(tag, "random", f"done {res[tag]['random']['done']*100:.1f}%")
    # the one-village agent on its own village
    own = evaluate(exp, co, [4242])
    # replays: the best-finishing villages, so the page can show the full chain; the table above is the unbiased number
    reps = replays or dict(test=3, stress=3)
    shown = []
    for tag, size, dist, seeds in (("test", (72, 48), None, TEST_SEEDS), ("stress", (96, 56), 5, STRESS_SEEDS)):
        order = sorted(res[tag]["many"]["per"], key=lambda p: -p["done"])
        cand = [p["seed"] for p in order[:reps[tag] + 2]]
        # prefer variety: biggest first, but keep a mix
        for s in cand[:reps[tag]]:
            V = generate(s, size, dist)
            rec = record(exp, cm, V)
            shown.append(dict(tag=tag, village=village_json(V, rec), seed=s))
            say("replay", tag, s, f"finished {rec['finished']*100:.0f}%")
    # gallery: 30 test villages with a verdict each
    gal = []
    for p in res["test"]["many"]["per"][:30]:
        V = generate(p["seed"])
        gal.append(dict(seed=p["seed"], name=village_name(p["seed"]), districts=V.n_districts, stages=p["stages"], done=p["done"],
                        progress=p["progress"], img=_webp(render_base(V, "day", 6, 3), 72), size=[V.W, V.H]))
    data = dict(log={k: v for k, v in pm["log"].items() if k != "champions"}, log_one={k: v for k, v in po["log"].items() if k != "champions"},
                champion=dict(many=gm, one=go), results=res, own=own, shown=shown, gallery=gal,
                setup=dict(agents=pm["agents"], steps=pm["steps"], hidden=list(pm["hidden"]), genes=int(len(cm)),
                           gens=int(pm["log"]["gen"][-1]), maps_per_gen=4, maps_seen=int(pm["log"]["maps_seen"][-1]),
                           test=len(TEST_SEEDS), stress=len(STRESS_SEEDS), val=len(VAL_SEEDS)))
    tpl = template or os.path.join(os.path.dirname(__file__), "template.html")
    html = open(tpl, encoding="utf-8").read().replace("/*__DATA__*/null", json.dumps(data, separators=(",", ":")))
    open(out_html, "w", encoding="utf-8").write(html)
    say("wrote", out_html, f"{len(html)/1e6:.1f} MB")
    return data


_STAGE_KIND = {"fetch": 0, "workshop": 1, "cross": 2, "final": 3}
_PART_ID = {"planks": 1, "rope": 2, "nails": 3, "key": 4}
_DECOR_ID = {"well": 0, "market": 1, "lamp": 2, "workshop": 3, "gatehouse": 4}


def village_live_dict(V, py_scores=None, dataset="test") -> dict:
    """Serialize a ``Village`` for ``live_engine.js``, ``diorama_template.html``, and ``live_template.html``."""
    return {
        "seed": int(V.seed),
        "name": village_name(int(V.seed)),
        "set": str(dataset),
        "W": int(V.W),
        "H": int(V.H),
        "start": [int(V.start[0]), int(V.start[1])],
        "target": [int(V.target[0]), int(V.target[1])],
        "wind": float(V.wind),
        "kind": base64.b64encode(V.kind.astype(np.uint8).tobytes()).decode("ascii"),
        "barriers": [
            {
                "kind": b["kind"],
                "cells": [[int(c[0]), int(c[1])] for c in b["cells"]],
                "axis": b["axis"],
                "index": int(b["index"]),
                "access": [int(b["access"][0]), int(b["access"][1])],
                "landing": [int(b["landing"][0]), int(b["landing"][1])],
            }
            for b in V.barriers
        ],
        "stages": [
            [
                _STAGE_KIND.get(s["kind"], 0),
                int(s["cell"][0]),
                int(s["cell"][1]),
                int(s.get("barrier", -1)),
                _PART_ID.get(str(s.get("part", "")), 0),
                str(s["label"]),
            ]
            for s in V.stages
        ],
        "carts": [
            {
                "path": [[int(p[0]), int(p[1])] for p in c["path"]],
                "period": int(c["period"]),
                "phase": int(c["phase"]),
                "kind": c["kind"],
            }
            for c in V.carts
        ],
        "houses": [
            [
                int(h["x"]),
                int(h["y"]),
                int(h["w"]),
                int(h["h"]),
                int(h.get("roof", i % 6)),
                1 if h.get("windmill") else 0,
            ]
            for i, h in enumerate(V.houses)
        ],
        "decor": [
            [_DECOR_ID[dc["type"]], int(dc["x"]), int(dc["y"])]
            for dc in V.decor
            if dc["type"] in _DECOR_ID
        ],
        "py": dict(py_scores or {"many": 0.0, "one": 0.0, "random": 0.0}),
    }


def reference_snapshot(exp, genome, V, n_agents=8, t_snap=30) -> dict:
    """Record exact Python sensor/hidden/output tensors for the JS ``verifyPort()`` check."""
    w = to_world(V, n_agents, retire=False)
    genomes = np.repeat(np.asarray(genome, np.float32)[None], n_agents, 0)
    sim = exp._sim([(w.species_list[0], genomes)], steps=max(t_snap + 5, 60), world=w)
    for _ in range(t_snap):
        if sim.alive_count <= 0:
            break
        sim.step()
    q = quest(sim)
    idx = np.arange(sim.n, dtype=np.int32)
    inp = sim._sense(idx)
    acts = exp.spec.model.activations(sim.G[idx], inp, exp.spec.n_in, exp.spec.n_out)
    hid = acts[1]
    out = acts[-1]
    stg_idx = np.minimum(q.stage[idx], max(0, q.S - 1))
    pas = ((sim.tc[idx, q.pass_id] > 0) | (q.kind[stg_idx] == _STAGE_KIND["cross"])).astype(int)
    return {
        "seed": int(V.seed),
        "t": int(sim.t),
        "x": [float(v) for v in sim.x[idx]],
        "y": [float(v) for v in sim.y[idx]],
        "stage": [int(v) for v in q.stage[idx]],
        "pas": [int(v) for v in pas],
        "inp": [[float(x) for x in row] for row in inp],
        "hid": [[float(x) for x in row] for row in hid],
        "out": [[float(x) for x in row] for row in out],
    }


def village_study_data(many_exp, many_genome, one_genome=None, *, test_seeds=None, stress_seeds=None,
                       n_eval_agents=40, steps=900, seed=1) -> dict:
    """Evaluate trained traveller genomes across held-out & larger villages for interactive viewers."""
    t_seeds = list(test_seeds) if test_seeds is not None else list(TEST_SEEDS[:12])
    s_seeds = list(stress_seeds) if stress_seeds is not None else list(STRESS_SEEDS[:4])
    rng = np.random.default_rng(int(seed) + 77)
    g_many = np.asarray(many_genome, np.float32)
    g_one = np.asarray(one_genome, np.float32) if one_genome is not None else g_many
    g_rand = np.asarray(many_exp.spec.random_genomes(1, rng)[0], np.float32)

    brains = {"many": g_many, "one": g_one, "random": g_rand}
    villages = []
    summary = {k: {"test": [], "larger": []} for k in brains}
    for dset, size, dist, seeds in (
        ("test", (72, 48), None, t_seeds),
        ("larger", (96, 56), 5, s_seeds),
    ):
        for s in seeds:
            V = generate(int(s), size, dist)
            py_scores = {}
            for name, g in brains.items():
                w = to_world(V, n_eval_agents)
                _, r = run_village(many_exp, np.repeat(g[None], n_eval_agents, 0), w, steps=steps)
                pct = float(r["done"] * 100.0)
                py_scores[name] = pct
                summary[name][dset].append(pct)
            villages.append(village_live_dict(V, py_scores=py_scores, dataset=dset))

    ref = []
    if t_seeds:
        V_ref = generate(int(t_seeds[0]), (72, 48), None)
        ref.append(reference_snapshot(many_exp, g_many, V_ref))

    return {
        "brains": {k: [float(x) for x in v] for k, v in brains.items()},
        "villages": villages,
        "ref": ref,
        "summary": {
            k: {
                "test_mean": float(np.mean(v["test"])) if v["test"] else 0.0,
                "larger_mean": float(np.mean(v["larger"])) if v["larger"] else 0.0,
            }
            for k, v in summary.items()
        },
    }


def _render_live_html(template_name: str, data: dict, out_html: str) -> str:
    here = os.path.dirname(os.path.abspath(__file__))
    tpl = open(os.path.join(here, template_name), encoding="utf-8").read()
    engine = open(os.path.join(here, "live_engine.js"), encoding="utf-8").read()
    payload = {k: data[k] for k in ("brains", "villages", "ref")}
    html = tpl.replace("/*__ENGINE__*/", engine).replace("/*__DATA__*/null", json.dumps(payload, separators=(",", ":")))
    with open(out_html, "w", encoding="utf-8") as f:
        f.write(html)
    return out_html


def build_diorama_html(data: dict, out_html: str) -> str:
    """Write the offline interactive 3D Three.js Village Diorama viewer."""
    return _render_live_html("diorama_template.html", data, out_html)


def build_live_html(data: dict, out_html: str) -> str:
    """Write the offline interactive 2D live Village Brain Inspector viewer."""
    return _render_live_html("live_template.html", data, out_html)

