"""``python -m agentforge.evolve.slime.cli slime.html`` evolves slimes and writes the 3D page."""
import argparse

from .evolve import evolve_slimes
from .page import build_slime_page


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("out")
    ap.add_argument("--generations", type=int, default=1200)
    ap.add_argument("--population", type=int, default=128)
    ap.add_argument("--seed", type=int, default=31)
    a = ap.parse_args()
    s = evolve_slimes(generations=a.generations, population=a.population, seed=a.seed, progress=print)
    print(build_slime_page(s, a.out))


if __name__ == "__main__":
    main()
