"""PawPal+ backend: owners, pets, care tasks, and daily scheduling.

Class stubs generated from diagrams/uml.mmd. Method bodies are not implemented yet.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum


class Priority(Enum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"


@dataclass
class Task:
    title: str
    duration_minutes: int
    priority: Priority
    category: str = "general"
    preferred_time: str | None = None  # "HH:MM", optional

    def priority_score(self) -> int:
        """Return a numeric score used to rank tasks (higher = more important)."""
        raise NotImplementedError


@dataclass
class Pet:
    name: str
    species: str
    age: int | None = None
    tasks: list[Task] = field(default_factory=list)

    def add_task(self, task: Task) -> None:
        raise NotImplementedError

    def remove_task(self, title: str) -> None:
        raise NotImplementedError


@dataclass
class Owner:
    name: str
    available_minutes: int
    day_start: str = "08:00"  # "HH:MM"
    preferences: list[str] = field(default_factory=list)
    pets: list[Pet] = field(default_factory=list)

    def add_pet(self, pet: Pet) -> None:
        raise NotImplementedError

    def get_pet(self, name: str) -> Pet:
        raise NotImplementedError


@dataclass
class ScheduledTask:
    task: Task
    start_time: str  # "HH:MM"
    end_time: str  # "HH:MM"
    reason: str


@dataclass
class DailyPlan:
    pet: Pet
    scheduled: list[ScheduledTask] = field(default_factory=list)
    skipped: list[Task] = field(default_factory=list)

    def total_minutes(self) -> int:
        raise NotImplementedError

    def explain(self) -> str:
        """Return a human-readable explanation of why each task was chosen and when."""
        raise NotImplementedError


class Scheduler:
    def __init__(self, owner: Owner) -> None:
        self.owner = owner

    def build_plan(self, pet: Pet) -> DailyPlan:
        """Choose and order the pet's tasks to fit the owner's available time."""
        raise NotImplementedError

    def _sort_tasks(self, tasks: list[Task]) -> list[Task]:
        raise NotImplementedError

    def _fits_in_time(self, task: Task, remaining: int) -> bool:
        raise NotImplementedError
