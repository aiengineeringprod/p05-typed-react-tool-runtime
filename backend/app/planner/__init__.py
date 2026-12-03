"""Planner selection. The runtime depends only on the Planner protocol, never on a vendor name."""

from typing import Any

from .azure_openai import AzureOpenAIPlanner
from .base import Planner, PlannerDecision, PlannerError
from .fixture import FixturePlanner, faults_for_scenario

__all__ = [
    "AzureOpenAIPlanner",
    "FixturePlanner",
    "Planner",
    "PlannerDecision",
    "PlannerError",
    "build_planners",
    "faults_for_scenario",
]


def build_planners(settings: Any) -> dict[str, Planner]:
    return {
        "fixture": FixturePlanner(),
        "azure_openai": AzureOpenAIPlanner.from_settings(settings),
    }
