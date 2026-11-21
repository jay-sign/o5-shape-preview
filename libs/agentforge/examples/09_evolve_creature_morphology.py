"""Evolve 3D creature morphologies using MAP-Elites Quality-Diversity in MuJoCo physics."""
from pathlib import Path

from agentforge import Evolver


def main():
    output = Path(__file__).resolve().parents[1] / "outputs"
    output.mkdir(parents=True, exist_ok=True)

    print("Running MAP-Elites creature body-brain co-evolution across behavioral niches...")
    evolver = Evolver(
        search_space="morphology",
        algorithm="MAP-Elites",
        population_size=12,
        seed=42,
    )

    outcome = evolver.run(generations=4, eval_steps=120)

    champion = outcome.best_genome
    mjcf_path = outcome.export_mjcf(output / "champion_creature.xml")
    archive_path = outcome.archive.save_archive_json(output / "morphology_archive.json")

    print(f"Evolution Complete!")
    print(f"  Best Fitness: {outcome.best_fitness:.2f}")
    print(f"  Champion Limbs: {champion.num_limbs}")
    print(f"  Champion Torso Length: {champion.trunk_length:.3f}m")
    print(f"  Archive Niches Covered: {outcome.archive.coverage * 100:.1f}%")
    print(f"  Exported MuJoCo Model: {mjcf_path}")
    print(f"  Exported Archive JSON: {archive_path}")


if __name__ == "__main__":
    main()
