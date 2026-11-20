import json, urllib.request
import numpy as np
import pytest
import petrilab as pt
from petrilab import stats as st


def left_world():
    w = pt.World(24, 16, seed=0)
    wall = w.add("Wall", solid=True); zone = w.add("Zone", floor=True)
    w.border(wall); w.fill(zone, (1, 1, 11, 14))
    a = w.species("A", count=60).require(st.alive(), st.ends_on(zone))
    return w, a


def test_world_painting_and_field():
    w = pt.World(10, 6)
    wall = w.add("Wall", solid=True); goal = w.add("Goal", floor=True)
    w.border(wall); w.fill(wall, (5, 1, 5, 3)); w.put(goal, 8, 1)
    f = w.field(goal)
    assert f["d"][1 * 10 + 8] == 0
    assert f["d"][1 * 10 + 1] > 7            # has to walk around the wall
    assert f["c"][1 * 10 + 1] < f["c"][1 * 10 + 7]


def test_door_blocks_compass_until_key():
    w = pt.World(12, 5)
    wall = w.add("Wall", solid=True); key = w.add("Key"); door = w.add("Door", solid=True, unlocked_by=key); goal = w.add("Goal", floor=True)
    w.border(wall); w.fill(door, (6, 1, 6, 3)); w.put(goal, 10, 2)
    assert w.field(goal, closed=True)["d"][2 * 12 + 2] < 0
    assert w.field(goal, closed=False)["d"][2 * 12 + 2] > 0


def test_rule_vocabulary():
    w, a = left_world()
    assert len(a.requirements) == 2
    with pytest.raises(TypeError):
        a.require(st.distance())          # numeric measure needs a comparison
    a.prefer(st.distance(), -st.first_reach(w.materials[1]))
    assert [p.direction for p in a.preferences] == [1, -1]


def test_brain_shapes_and_forward():
    w, a = left_world()
    sp = pt.Brain(hidden=(6, 4), memory=2, sprint=True).build(w)
    assert sp.sizes[0] == len(sp.in_names) and sp.sizes[-1] == len(sp.out_names) == 5
    g = sp.random_genomes(7, np.random.default_rng(0))
    out = sp.forward(g, np.zeros((7, sp.sizes[0]), np.float32))
    assert out.shape == (7, 5) and np.all(np.abs(out) <= 1)


def test_sim_runs_and_stays_in_bounds():
    e = pt.Experiment(*[left_world()[0]], steps=60, seed=1)
    sim = e.simulate(None)
    for _ in range(60): sim.step()
    assert sim.x[:sim.n].min() >= 0 and sim.x[:sim.n].max() <= sim.W and sim.alive_count > 0


def test_learning_left_side():
    e = pt.Experiment(left_world()[0], pt.Brain(), steps=200, seed=3)
    e.train(25, verbose=False)
    first, last = e.history[0][e.world.species_list[0]].success, e.history[-1][e.world.species_list[0]].success
    assert last > first + 20 and last > 60


def test_trained_beats_untrained():
    e = pt.templates.left_side_survives(seed=5); e.train(20, verbose=False)
    b = e.benchmark(agents=30)
    assert b["champions"]["Agent"] > b["untrained"]["Agent"] + 15


def test_predator_catches_prey_and_interaction():
    w = pt.World(12, 8); wall = w.add("Wall", solid=True); w.border(wall)
    prey = w.species("Prey", count=1); pred = w.species("Pred", count=1)
    w.interact(pred, prey)
    e = pt.Experiment(w, pt.Brain(), steps=5)
    g = e.spec.random_genomes(1, e.rng)
    sim = e._sim([(prey, g), (pred, g)])
    sim.x[:2] = [5.0, 5.2]; sim.y[:2] = [4.0, 4.0]; sim.cell[:2] = 4 * 12 + 5
    sim.step()
    assert not sim.alive[0] and sim.caught[1, prey.id] == 1


def test_open_mode_runs():
    e = pt.templates.survival_economy(seed=1)
    sim = e.run_open(600, verbose=False)
    assert len(sim.log) == 6 and sim.alive_count > 0


def test_save_load_roundtrip(tmp_path):
    e = pt.templates.left_side_survives(seed=1); e.train(2, verbose=False)
    p = tmp_path / "e.pkl"; e.save(str(p))
    e2 = pt.Experiment.load(str(p))
    assert len(e2.history) == 2
    assert np.allclose(e2.history[1][e2.world.species_list[0]].champion, e.history[1][e.world.species_list[0]].champion)


def test_outputs(tmp_path):
    e = pt.templates.key_and_door(seed=1); e.train(1, verbose=False)
    e.render(str(tmp_path / "a.png"), steps=5); e.gif(str(tmp_path / "a.gif"), steps=6)
    e.replay(str(tmp_path / "r.html"), steps=6); e.plot_progress(str(tmp_path / "p.png")); e.plot_brain(str(tmp_path / "b.png"))
    for f in ("a.png", "a.gif", "r.html", "p.png", "b.png"):
        assert (tmp_path / f).stat().st_size > 1000


def test_playground_server():
    e = pt.templates.left_side_survives(seed=1); e.train(1, verbose=False)
    pg = e.playground(open_browser=False)
    try:
        s = json.load(urllib.request.urlopen(pg.url + "api/state"))
        n0 = len(s["agents"])
        urllib.request.urlopen(urllib.request.Request(pg.url + "api/cmd", data=json.dumps(dict(cmd="drop", x=6, y=6, sp=1)).encode(), method="POST"))
        assert len(json.load(urllib.request.urlopen(pg.url + "api/state"))["agents"]) > n0
        assert b"petrilab" in urllib.request.urlopen(pg.url).read()
    finally:
        pg.stop()


def test_report_trails_and_dark(tmp_path):
    import numpy as np
    from petrilab.render import render_sim
    e = pt.templates.predators_and_prey(seed=1); e.train(1, verbose=False)
    e.report(str(tmp_path / "r.png"), benchmark=False)
    s = e.simulate(None)
    tr = []
    for _ in range(6):
        s.step(); tr.append(np.stack([s.x[:s.n], s.y[:s.n]], 1).copy())
    img = render_sim(s, str(tmp_path / "d.png"), theme_name="dark", trails=np.stack(tr), highlight=True, title="t", subtitle="s")
    assert img.size[0] > 800 and (tmp_path / "r.png").stat().st_size > 5000


def test_plain_solid_uses_theme_ink():
    w = pt.World(8, 6)
    assert w.add("Wall", solid=True).color == ""
    assert w.add("Door", solid=True, unlocked_by=w.add("Key")).color != ""


def test_custom_measure_and_step_hook():
    import numpy as np
    w = pt.World(24, 16, seed=0)
    wall = w.add("Wall", solid=True); w.border(wall)
    near = pt.custom(lambda s: -np.hypot(s.x[:s.n] - s.W / 2, s.y[:s.n] - s.H / 2), "closeness to centre")
    w.species("A", count=80).require(near >= -3).prefer(near)
    calls = []
    e = pt.Experiment(w, pt.Brain(), steps=150, seed=1, on_step=lambda sim: calls.append(sim.t))
    e.train(40, verbose=False)
    s = e.history[0][w.species_list[0]].success, e.history[-1][w.species_list[0]].success
    assert s[1] > s[0] + 15 and len(calls) == 40 * 150


def _left(model=None, **kw):
    w = pt.World(24, 16, seed=0)
    wall = w.add("Wall", solid=True); zone = w.add("Zone", floor=True)
    w.border(wall); w.fill(zone, (1, 1, 11, 14))
    w.species("A", count=60).require(st.alive(), st.ends_on(zone))
    return pt.Experiment(w, pt.Brain(model=model, **kw), steps=150, seed=2)


@pytest.mark.parametrize("model", [pt.models.GRU(8), pt.models.Recurrent(8), pt.models.MLP((10, 6), activation="relu")])
def test_swappable_models_learn(model):
    e = _left(model); e.train(18, verbose=False)
    sp = e.world.species_list[0]
    assert e.history[-1][sp].success > e.history[0][sp].success + 15


def test_custom_model_function():
    import numpy as np
    def fwd(G, x):                                   # a plain linear policy, written by hand
        n_in = x.shape[1]
        return np.tanh(np.einsum("noi,ni->no", G[:, :2 * n_in].reshape(-1, 2, n_in), x))
    m = pt.models.Custom(fwd, n_params=lambda i, o: 2 * i, name="linear")
    e = _left(m); e.train(15, verbose=False)
    sp = e.world.species_list[0]
    assert e.spec.glen == 2 * e.spec.n_in and e.history[-1][sp].success > e.history[0][sp].success + 10


def test_custom_sense_and_action_and_plots(tmp_path):
    import numpy as np
    seen = {"act": 0}
    def act_fn(sim, idx, v): seen["act"] += len(idx)
    b = pt.Brain(senses=[pt.sense("noise", lambda sim, idx: np.full(len(idx), .5))], actions=[pt.action("shout", act_fn)])
    e = _left(None, senses=b.senses, actions=b.actions); e.train(2, verbose=False)
    assert "noise" in e.spec.in_names and e.spec.out_names[-1] == "shout" and seen["act"] > 0
    e.plot_brain(str(tmp_path / "b.png")); e.report(str(tmp_path / "r.png"), benchmark=False)
    g = _left(pt.models.GRU(6)); g.train(1, verbose=False); g.plot_brain(str(tmp_path / "g.png"))


def test_species_specific_food():
    w = pt.World(10, 6, energy=True, drain=0.0)
    wall = w.add("Wall", solid=True); food = w.add("Food", edible=True, energy=40); w.border(wall)
    a = w.species("Eater", count=1); b = w.species("Ignorer", count=1)
    food.only_for = [a]
    e = pt.Experiment(w, pt.Brain(), steps=3)
    g = e.spec.random_genomes(1, e.rng)
    sim = e._sim([(a, g), (b, g)])
    w.obj[2, 5] = food.id; sim.obj[2 * 10 + 5] = food.id
    sim.x[:2] = 5.5; sim.y[:2] = 2.5; sim.cell[:2] = 2 * 10 + 4
    sim.e[:2] = 50
    sim.vx[:] = 0
    sim.G[:2] = 0
    sim.step()
    assert abs(sim.e[0] - 90) < 1e-3 and abs(sim.e[1] - 50) < 1e-3 and sim.eaten[food.id] == 1


def test_body_genotype_phenotype(tmp_path):
    body = pt.Body([pt.traits.size(), pt.traits.speed(), pt.traits.sight(), pt.traits.custom("fat", 0, 2, 1)])
    w = pt.World(16, 12, energy=True, seed=1)
    wall = w.add("Wall", solid=True); w.border(wall)
    food = w.add("Food", edible=True, energy=30, regrow=100); w.scatter(food, 25)
    w.species("Cell", count=20)
    e = pt.Experiment(w, pt.Brain(position=False, energy=True, body=body), mode="open", seed=2)
    spec = e.spec
    assert spec.n_genes == 4 and spec.glen == spec.n_brain + 4
    G = spec.random_genomes(10, e.rng)
    ph = spec.phenotype(G)
    assert ph.shape == (10, 4) and (ph[:, 0] >= 0.6).all() and (ph[:, 0] <= 1.8).all()
    M = spec.mutate(G, e.rng, "wild")
    assert (M[:, spec.n_brain:] >= 0).all() and (M[:, spec.n_brain:] <= 1).all()
    sim = e.run_open(600, verbose=False)
    assert sim.log and "size" in next(iter(sim.log[-1]["traits"].values()))
    e.plot_traits(str(tmp_path / "t.png")); e.portrait(str(tmp_path / "p.png")); e.plot_genotype(path=str(tmp_path / "g.png"), genome=sim.G[0])
    from petrilab.render import render_sim
    render_sim(sim, str(tmp_path / "r.png"), scale=10)
    from petrilab.playground import export_replay
    export_replay(sim, str(tmp_path / "rep.html"), steps=20)
    assert (tmp_path / "rep.html").stat().st_size > 1000


def test_morphology(tmp_path):
    m = pt.Morphology(organs=0.9)
    w = pt.World(20, 14, energy=True, seed=1)
    wall = w.add("Wall", solid=True); w.border(wall)
    food = w.add("Food", edible=True, energy=38, regrow=100); w.scatter(food, 30)
    w.species("Cell", count=20); w.species("Hunter", count=0)
    w.interact(w.species_list[1], w.species_list[0], kill=True, gain=40)
    e = pt.Experiment(w, pt.Brain(position=False, energy=True, body=m), mode="open", seed=2)
    G = e.spec.random_genomes(50, e.rng)
    d = m.derived(e.spec.phenotype(G))
    assert d["speed"].min() >= 0.3 and d["defense"].max() < 1 and (d["sight"] >= 3).all()
    M = e.spec.mutate(G, e.rng, "wild")
    assert M.shape == G.shape and M[:, e.spec.n_brain:].min() >= 0 and M[:, e.spec.n_brain:].max() <= 1
    sim = e.run_open(1200, verbose=False)
    assert sim.alive[:sim.n].sum() > 0 and not (sim.sp[:sim.n][sim.alive[:sim.n]] == 2).any()   # empty species is not rescued
    assert sim.log[-1]["morph"]
    e.gallery(str(tmp_path / "g.png")); e.plot_organs(str(tmp_path / "o.png")); e.plot_tradeoffs(str(tmp_path / "t.png")); e.portrait(str(tmp_path / "p.png"))
    from petrilab.render import render_sim
    render_sim(sim, str(tmp_path / "r.png"), scale=12)
    from petrilab.playground import export_replay
    export_replay(sim, str(tmp_path / "rep.html"), steps=15)
    assert "shapes" in (tmp_path / "rep.html").read_text()


def _small_morph_exp(seed=1, frozen=False):
    w = pt.World(24, 16, energy=True, seed=seed)
    wall = w.add("Wall", solid=True); w.border(wall)
    food = w.add("Food", edible=True, energy=38, regrow=150); w.scatter(food, 40)
    w.species("Cell", count=40)
    body = pt.Morphology(rate=0, organ_rate=0, duplication=0) if frozen else pt.Morphology()
    return pt.Experiment(w, pt.Brain(position=False, energy=True, body=body), mode="open", seed=seed)


def test_lineages_and_clade_shares(tmp_path):
    e = _small_morph_exp()
    sim = e.run_open(2500, verbose=False)
    from petrilab.plots import clade_shares
    ts, order, share = clade_shares(sim, 1, top=5)
    assert len(ts) and np.allclose(share.sum(0), 1.0)
    child = [u for u, v in sim.lineage.items() if v[0] != -1]
    assert child and all(sim.lineage[sim.lineage[u][0]][2] == sim.lineage[u][2] for u in child if sim.lineage[u][0] in sim.lineage)
    e.plot_lineages(str(tmp_path / "l.png"))


def test_study_and_lab_report(tmp_path):
    st = pt.Study(lambda seed, frozen=False: _small_morph_exp(seed, frozen), {"evolving": {}, "frozen": {"frozen": True}}, seeds=[1, 2], steps=800)
    st.run(workers=2, verbose=False)
    assert len(st.runs) == 4
    txt = st.compare("cells", "Cell")
    assert "evolving" in txt and "frozen" in txt
    st.plot("cells", str(tmp_path / "s.png"), species="Cell"); st.plot_effects(["cells", "speed"], str(tmp_path / "f.png"), species="Cell")
    st.save(str(tmp_path / "s.pkl")); assert pt.Study.load(str(tmp_path / "s.pkl")).runs.keys() == st.runs.keys()
    e = _small_morph_exp()
    e.run_open(2500, verbose=False)
    out = e.lab_report(str(tmp_path / "r.html"), title="t", epochs=[(1000, "x")], study=st, replay_steps=20)
    page = open(out, encoding="utf-8").read()
    assert "unavailable" not in page and "srcdoc" in page and page.count("data:image/png") >= 12


def test_village_generator_is_solvable_and_varied():
    from petrilab.village import generate
    from petrilab.village.gen import check_solvable
    vs = [generate(s) for s in range(25)] + [generate(s, (96, 56), 5) for s in range(5)]
    assert all(check_solvable(v) for v in vs)
    assert len({v.summary().split(":", 1)[1] for v in vs}) > 10


def test_village_quest_enforces_doors_and_trains_on_many_maps():
    import numpy as np
    from petrilab.village import generate, to_world, run_village, village_experiment, quest
    exp = village_experiment(0, agents=30, steps=200, maps_per_gen=2)
    exp.train(2, verbose=False)
    assert exp.maps_seen >= 4
    w = to_world(generate(3), 20)
    sim, r = run_village(exp, np.repeat(exp.history[-1][exp.world.species_list[0]].champion[None], 20, 0), w, 200)
    q = quest(sim)
    assert 0 <= r["progress"] <= 1 and q.S == len(w.village.stages)
    assert exp.evaluate_maps([w], agents=10, steps=100)
