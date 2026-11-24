"""Fill a project folder with a 2D world and two finished demo experiments (run by scenario.cjs)."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from kernel import world_2d
from project import Project
from workflows.alien_life import AlienLifeWorkflow
from workflows.base import WorkflowContext
from workflows.flood_mitigation import FloodMitigationWorkflow

proj = Path(sys.argv[1])
world_2d.write(world_2d.generate("streets", 4, 48, 36), proj)
for wf, kw in ((FloodMitigationWorkflow(), dict(inflow_m3s=300.0, duration_h=0.5)), (AlienLifeWorkflow(), dict(planet="mars", steps=1500, seeds=2))):
    r = wf.run(WorkflowContext(project=Project(proj), reporter=None, cancel_token=lambda: False), **kw)
    print(wf.id, r["success"], len(r["artifacts"]))
