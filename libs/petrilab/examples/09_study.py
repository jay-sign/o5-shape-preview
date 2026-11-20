"""Is it real? The evolving-bodies pond, repeated over seeds, against a frozen-body control.

    python 09_study.py [seeds] [steps] [workers]

Each condition runs on the same seeds. Writes study_*.png, study.pkl and prints a bootstrap comparison. With a few
seeds, expect wide intervals: the point of a Study is to show how much a single run can mislead.
"""
import sys, importlib.util, pathlib
import petrilab as pt

spec = importlib.util.spec_from_file_location("bodies", pathlib.Path(__file__).with_name("08_evolving_bodies.py"))
bodies = importlib.util.module_from_spec(spec); spec.loader.exec_module(bodies)


def build(seed, control=False):
    return bodies.build(seed=seed, control=control)[0]


if __name__ == "__main__":
    n = int(sys.argv[1]) if len(sys.argv) > 1 else 4
    steps = int(sys.argv[2]) if len(sys.argv) > 2 else 36000
    workers = int(sys.argv[3]) if len(sys.argv) > 3 else 2
    study = pt.Study(build, {"evolving bodies": {}, "frozen bodies": {"control": True}}, seeds=range(1, n + 1), steps=steps, epochs=bodies.EPOCHS)
    study.run(workers=workers)
    study.save("study.pkl")
    for sp in ("Cell", "Hunter"):
        for m in ("cells", "speed", "n_spikes", "defense", "n_flagella", "sight"):
            print(study.compare(m, sp))
    for m in ("cells", "speed", "n_spikes"):
        study.plot(m, f"study_{m}.png")
    study.plot_effects(["cells", "speed", "defense", "n_spikes", "n_flagella", "sight"], "study_effects.png", species="Cell")
