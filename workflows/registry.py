"""Workflow registry mapping workflows to their execution instances and tool metadata."""

from __future__ import annotations

from typing import Any
from .base import BaseWorkflow
from .world_generation import WorldGenerationWorkflow
from .experiment_simulation import ExperimentSimulationWorkflow
from .experiment_resume import ExperimentResumeWorkflow
from .surrogate_optimize import SurrogateOptimizeWorkflow
from .executive_deck import ExecutiveDeckWorkflow
from .seismic_structural import SeismicStructuralWorkflow
from .ballistics_trajectory import BallisticsTrajectoryWorkflow
from .blender_visual_physics import BlenderVisualPhysicsWorkflow
from .flood_mitigation import FloodMitigationWorkflow
from .traffic_layout import TrafficLayoutWorkflow
from .policy_training import PolicyTrainingWorkflow
from .route_navigation import RouteNavigationWorkflow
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
from .fit_to_data import FitToDataWorkflow
from .sensitivity import SensitivityWorkflow
from .stadium_event import StadiumEventWorkflow
from .voting_systems import VotingSystemsWorkflow
from .slime_race import SlimeRaceWorkflow
from .driving_navigation import DrivingNavigationWorkflow
from .soft_creatures import SoftCreaturesWorkflow
from .village_life import VillageLifeWorkflow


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
        SurrogateOptimizeWorkflow(),
        ExecutiveDeckWorkflow(),
        SeismicStructuralWorkflow(),
        BallisticsTrajectoryWorkflow(),
        BlenderVisualPhysicsWorkflow(),
        FloodMitigationWorkflow(),
        TrafficLayoutWorkflow(),
        PolicyTrainingWorkflow(),
        RouteNavigationWorkflow(),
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
        FitToDataWorkflow(),
        SensitivityWorkflow(),
        StadiumEventWorkflow(),
        VotingSystemsWorkflow(),
        SlimeRaceWorkflow(),
        DrivingNavigationWorkflow(),
        SoftCreaturesWorkflow(),
        VillageLifeWorkflow(),
    ))


__all__ = ["WorkflowRegistry", "default_registry"]
