"""Test BlenderVisualPhysicsWorkflow on Spaceship Interior (Validation of Generality)."""

from pathlib import Path
import project
from workflows.base import WorkflowContext
from workflows.blender_visual_physics import BlenderVisualPhysicsWorkflow

def test_spaceship():
    proj_dir = Path("projects/exact_matching_sci_spaceship_interior__16742a").resolve()
    proj = project.Project(proj_dir)
    exp = proj.experiment()
    print(f"Created spaceship test experiment: {exp.id}")

    ctx = WorkflowContext(project=proj, experiment=exp)
    wf = BlenderVisualPhysicsWorkflow()

    print("Running generalized workflow on Spaceship Interior (action='room_spin', 36 frames)...")
    res = wf.run(
        ctx,
        action="room_spin",
        source_blend=str(proj_dir / "scene.blend"),
        frames=36,
        fps=24,
        revolutions=1.0,
        render_mode="preview_stills",
    )

    import json
    print("Spaceship Workflow Result:")
    print(json.dumps(res, indent=2))

    print("\nArtifacts produced:")
    for p in exp.artifacts_dir.iterdir():
        print(f"  - {p.name} ({p.stat().st_size} bytes)")

if __name__ == "__main__":
    test_spaceship()
