"""Workflow registry mapping workflows to their execution instances and tool metadata."""

from __future__ import annotations

from typing import Any
from .base import BaseWorkflow
from .world_generation import WorldGenerationWorkflow
from .experiment_simulation import ExperimentSimulationWorkflow
from .experiment_resume import ExperimentResumeWorkflow
from .drop_impact import DropImpactWorkflow
from .surrogate_optimize import SurrogateOptimizeWorkflow
from .executive_deck import ExecutiveDeckWorkflow
from .seismic_structural import SeismicStructuralWorkflow
from .domino_cascade import DominoCascadeWorkflow
from .ballistics_trajectory import BallisticsTrajectoryWorkflow
from .blender_visual_physics import BlenderVisualPhysicsWorkflow
from .outbreak_response import OutbreakResponseWorkflow
from .flood_mitigation import FloodMitigationWorkflow
from .traffic_layout import TrafficLayoutWorkflow
from .creature_evolution import CreatureEvolutionWorkflow
from .policy_training import PolicyTrainingWorkflow
from .route_navigation import RouteNavigationWorkflow
from .society_simulation import SocietySimulationWorkflow
from .origin_of_life import OriginOfLifeWorkflow
from .planet_survival import PlanetSurvivalWorkflow
from .cinematic_replay import CinematicReplayWorkflow
from .robot_course import RobotCourseWorkflow
from .city_whatif import CityWhatIfWorkflow
from .agent_evolution import AgentEvolutionWorkflow
from .rl_training import RLTrainingWorkflow
from .ecosystem_pond import EcosystemPondWorkflow
from .crowd_evacuation import CrowdEvacuationWorkflow
from .layout_design import LayoutDesignWorkflow
from .results_report import ResultsReportWorkflow
from .chain_reaction import ChainReactionWorkflow
from .creature_morphology import CreatureMorphologyWorkflow
from .society_rules import SocietyRulesWorkflow
from .alien_life import AlienLifeWorkflow
from .origin_complexity import OriginComplexityWorkflow
from .city_outbreak import CityOutbreakWorkflow
from .impact_damage import ImpactDamageWorkflow


class WorkflowRegistry:
    """Registry of invokable workflows."""

    def __init__(self, workflows: tuple[BaseWorkflow, ...] = ()) -> None:
        self._workflows: dict[str, BaseWorkflow] = {}
        for workflow in workflows:
            self.register(workflow)

    def register(self, workflow: BaseWorkflow) -> None:
        if workflow.id in self._workflows:
            raise ValueError(f"Workflow is already registered: {workflow.id}")
        self._workflows[workflow.id] = workflow

    def get(self, workflow_id: str) -> BaseWorkflow | None:
        return self._workflows.get(workflow_id)

    def get_by_tool_name(self, tool_name: str) -> BaseWorkflow | None:
        for wf in self._workflows.values():
            if wf.tool_name == tool_name:
                return wf
        return None

    def all(self) -> tuple[BaseWorkflow, ...]:
        return tuple(self._workflows.values())


def default_registry() -> WorkflowRegistry:
    """Return the default registry with all active workflows."""
    return WorkflowRegistry((
        WorldGenerationWorkflow(),
        ExperimentSimulationWorkflow(),
        ExperimentResumeWorkflow(),
        DropImpactWorkflow(),
        SurrogateOptimizeWorkflow(),
        ExecutiveDeckWorkflow(),
        SeismicStructuralWorkflow(),
        DominoCascadeWorkflow(),
        BallisticsTrajectoryWorkflow(),
        BlenderVisualPhysicsWorkflow(),
        OutbreakResponseWorkflow(),
        FloodMitigationWorkflow(),
        TrafficLayoutWorkflow(),
        CreatureEvolutionWorkflow(),
        PolicyTrainingWorkflow(),
        RouteNavigationWorkflow(),
        SocietySimulationWorkflow(),
        OriginOfLifeWorkflow(),
        PlanetSurvivalWorkflow(),
        CinematicReplayWorkflow(),
        RobotCourseWorkflow(),
        CityWhatIfWorkflow(),
        AgentEvolutionWorkflow(),
        RLTrainingWorkflow(),
        EcosystemPondWorkflow(),
        CrowdEvacuationWorkflow(),
        LayoutDesignWorkflow(),
        ResultsReportWorkflow(),
        ChainReactionWorkflow(),
        CreatureMorphologyWorkflow(),
        SocietyRulesWorkflow(),
        AlienLifeWorkflow(),
        OriginComplexityWorkflow(),
        CityOutbreakWorkflow(),
        ImpactDamageWorkflow(),
    ))


__all__ = ["WorkflowRegistry", "default_registry"]
