"""``python -m agentforge.evolve.creature_cli out.html`` evolves creatures and writes the 3D page."""
import argparse

from .creature_page import build_creature_page
from .creatures import evolve_creatures, make_course


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("out")
    ap.add_argument("--generations", type=int, default=140)
    ap.add_argument("--population", type=int, default=64)
    ap.add_argument("--difficulty", type=float, default=0.3)
    ap.add_argument("--seed", type=int, default=11)
    a = ap.parse_args()
    s = evolve_creatures(generations=a.generations, population=a.population, seed=a.seed, duration=26.0,
                         course=make_course(3, a.difficulty), progress=print)
    print(build_creature_page(s, a.out))


if __name__ == "__main__":
    main()
