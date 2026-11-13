"""Test BlenderVisualPhysicsWorkflow execution."""

from pathlib import Path
import project
from workflows.base import WorkflowContext
from workflows.blender_visual_physics import BlenderVisualPhysicsWorkflow

def test_run():
    proj_dir = Path("projects/warm_school_classroom_quiet_afternoon__278d4a").resolve()
    proj = project.Project(proj_dir)
    exp = proj.experiment()
    print(f"Created test experiment: {exp.id} in {exp.dir}")

    ctx = WorkflowContext(project=proj, experiment=exp)
    wf = BlenderVisualPhysicsWorkflow()

    print("Running workflow with action='room_spin', frames=48, render_mode='preview_stills'...")
    res = wf.run(
        ctx,
        action="room_spin",
        source_blend=str(proj_dir / "scene.blend"),
        frames=48,
        fps=24,
        revolutions=1.0,
        render_mode="preview_stills",
    )

    print("Workflow Result:")
    import json
    print(json.dumps(res, indent=2))

    print("\nArtifacts in directory:")
    for p in exp.artifacts_dir.iterdir():
        print(f"  - {p.name} ({p.stat().st_size} bytes)")

if __name__ == "__main__":
    test_run()
