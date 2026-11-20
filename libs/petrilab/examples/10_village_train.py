"""Train travellers on a never-ending supply of different villages (or on just one), and track how well they do on
villages they have never seen.

    python 10_village_train.py many 320      # a fresh set of villages every generation
    python 10_village_train.py one 320       # the same village every generation

Writes village_<mode>.pkl (history, validation curve, champion genomes) every 20 generations.
"""
import pickle, sys, time
import numpy as np
import petrilab as pt
from petrilab.village import generate, to_world, village_experiment, run_village, quest

VAL_SEEDS = [9_000_000 + i for i in range(8)]       # never used for training; the test set lives at 8_000_000+


def main(mode="many", gens=320, seed=1, agents=140, steps=900, maps=4):
    exp = village_experiment(seed, agents=agents, steps=steps, maps_per_gen=maps if mode == "many" else 1,
                             fixed_seed=None if mode == "many" else 4242)
    val_worlds = [to_world(generate(s), 40) for s in VAL_SEEDS]
    log = dict(mode=mode, gen=[], success=[], progress=[], maps_seen=[], val_gen=[], val_done=[], val_prog=[], seconds=[], champions={})
    t0 = time.time()

    def cb(rec):
        sims = exp._last_sims
        log["gen"].append(rec.gen)
        log["success"].append(rec.species[1].success)
        log["progress"].append(float(np.mean([quest(s).best[:s.n].mean() / quest(s).S for s in sims])))
        log["maps_seen"].append(exp.maps_seen if mode == "many" else 1)
        log["seconds"].append(time.time() - t0)
        if rec.gen % 10 == 0 or rec.gen == 1:
            res = [run_village(exp, np.repeat(rec.species[1].champion[None], 40, 0), w)[1] for w in val_worlds]
            log["val_gen"].append(rec.gen); log["val_done"].append(float(np.mean([r["done"] for r in res]) * 100)); log["val_prog"].append(float(np.mean([r["progress"] for r in res])))
            log["champions"][rec.gen] = rec.species[1].champion.copy()
            print(f"[{mode}] gen {rec.gen:4d}  train {log['success'][-1]:5.1f}%  prog {log['progress'][-1]:.2f}   unseen villages: {log['val_done'][-1]:5.1f}% finish, progress {log['val_prog'][-1]:.2f}   ({time.time() - t0:.0f}s)", flush=True)
        if rec.gen % 20 == 0 or rec.gen == gens:
            pickle.dump(dict(log=log, population=exp.population[1], hidden=(16,), agents=agents, steps=steps), open(f"village_{mode}.pkl", "wb"))

    exp.train(gens, verbose=False, callback=cb)
    pickle.dump(dict(log=log, population=exp.population[1], hidden=(16,), agents=agents, steps=steps), open(f"village_{mode}.pkl", "wb"))
    return exp, log


if __name__ == "__main__":
    mode = sys.argv[1] if len(sys.argv) > 1 else "many"
    gens = int(sys.argv[2]) if len(sys.argv) > 2 else 320
    main(mode, gens)
