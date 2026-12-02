"""PawPal+ backend: owners, pets, care tasks, and daily scheduling.

The Scheduler builds ONE DailyPlan per owner per day, covering all of the
owner's pets, so the owner's available minutes and timeline are shared
across pets instead of being double-counted.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, time
from enum import Enum


# ---------------------------------------------------------------------------
# Time helpers: times are stored as datetime.time; arithmetic is done in
# "minutes since midnight". Strings ("HH:MM") are accepted for convenience
# and converted on construction.
# ---------------------------------------------------------------------------

def parse_time(value: time | str) -> time:
    """Convert an "HH:MM" string (or a time) into a datetime.time."""
    if isinstance(value, time):
        return value
    hours, minutes = value.strip().split(":")
    return time(int(hours), int(minutes))


def to_minutes(t: time) -> int:
    """Convert a time into minutes since midnight."""
    return t.hour * 60 + t.minute


def from_minutes(minutes: int) -> time:
    """Convert minutes since midnight back into a time."""
    return time(minutes // 60, minutes % 60)


def fmt(t: time) -> str:
    """Format a time as an "HH:MM" string."""
    return t.strftime("%H:%M")


class Priority(Enum):
    """Integer values make priorities directly comparable / sortable."""

    LOW = 1
    MEDIUM = 2
    HIGH = 3


@dataclass
class Task:
    title: str
    duration_minutes: int
    priority: Priority
    category: str = "general"
    preferred_time: time | str | None = None
    frequency: int = 1  # occurrences per day, e.g. feeding twice daily
    completed: bool = False
    description: str = ""

    def __post_init__(self) -> None:
        """Validate duration and frequency, and parse preferred_time strings."""
        if self.duration_minutes <= 0:
            raise ValueError(f"Task '{self.title}': duration must be positive")
        if self.frequency < 1:
            raise ValueError(f"Task '{self.title}': frequency must be >= 1")
        if self.preferred_time is not None:
            self.preferred_time = parse_time(self.preferred_time)

    def priority_score(self) -> int:
        """Return a numeric score used to rank tasks (higher = more important)."""
        return self.priority.value

    def mark_complete(self) -> None:
        """Mark this task as done."""
        self.completed = True

    def mark_incomplete(self) -> None:
        """Mark this task as not done (pending)."""
        self.completed = False

    def __str__(self) -> str:
        """Return a one-line, human-readable summary of the task."""
        when = fmt(self.preferred_time) if self.preferred_time else "any time"
        status = "done" if self.completed else "pending"
        repeat = f", x{self.frequency}/day" if self.frequency > 1 else ""
        return (f"{self.title} ({self.duration_minutes} min, {self.priority.name.lower()}, "
                f"{when}{repeat}) [{status}]")


@dataclass
class Pet:
    name: str
    species: str
    age: int | None = None
    tasks: list[Task] = field(default_factory=list)

    def add_task(self, task: Task) -> None:
        """Add a task to this pet, rejecting duplicate titles."""
        if any(t.title == task.title for t in self.tasks):
            raise ValueError(f"{self.name} already has a task titled '{task.title}'")
        self.tasks.append(task)

    def get_task(self, title: str) -> Task:
        """Return the task with the given title, or raise KeyError."""
        for task in self.tasks:
            if task.title == title:
                return task
        raise KeyError(f"{self.name} has no task titled '{title}'")

    def remove_task(self, title: str) -> None:
        """Remove the task with the given title."""
        self.tasks.remove(self.get_task(title))

    def pending_tasks(self) -> list[Task]:
        """Return the tasks that are not yet completed."""
        return [t for t in self.tasks if not t.completed]

    def completed_tasks(self) -> list[Task]:
        """Return the tasks that are already completed."""
        return [t for t in self.tasks if t.completed]


@dataclass
class Owner:
    name: str
    available_minutes: int
    day_start: time | str = "08:00"
    day_end: time | str = "20:00"
    preferences: list[str] = field(default_factory=list)  # preferred task categories
    pets: list[Pet] = field(default_factory=list)

    def __post_init__(self) -> None:
        """Validate available minutes and parse the day window times."""
        if self.available_minutes < 0:
            raise ValueError("available_minutes cannot be negative")
        self.day_start = parse_time(self.day_start)
        self.day_end = parse_time(self.day_end)
        if self.day_start >= self.day_end:
            raise ValueError("day_start must be before day_end")

    def add_pet(self, pet: Pet) -> None:
        """Add a pet to this owner, rejecting duplicate names."""
        if any(p.name == pet.name for p in self.pets):
            raise ValueError(f"{self.name} already has a pet named '{pet.name}'")
        self.pets.append(pet)

    def get_pet(self, name: str) -> Pet:
        """Return the pet with the given name, or raise KeyError."""
        for pet in self.pets:
            if pet.name == name:
                return pet
        raise KeyError(f"{self.name} has no pet named '{name}'")

    def remove_pet(self, name: str) -> None:
        """Remove the pet with the given name."""
        self.pets.remove(self.get_pet(name))

    def owns(self, pet: Pet) -> bool:
        """Return True if this exact pet object belongs to the owner."""
        return any(p is pet for p in self.pets)

    def all_tasks(self) -> list[tuple[Pet, Task]]:
        """Every task across all pets, paired with the pet it belongs to."""
        return [(pet, task) for pet in self.pets for task in pet.tasks]

    def pending_tasks(self) -> list[tuple[Pet, Task]]:
        """Every pending task across all pets, paired with its pet."""
        return [(pet, task) for pet, task in self.all_tasks() if not task.completed]


@dataclass
class ScheduledTask:
    pet: Pet
    task: Task
    start_time: time
    end_time: time
    reason: str

    @property
    def duration_minutes(self) -> int:
        """Length of this scheduled slot in minutes."""
        return to_minutes(self.end_time) - to_minutes(self.start_time)


@dataclass
class SkippedTask:
    pet: Pet
    task: Task
    reason: str


@dataclass
class DailyPlan:
    owner: Owner
    day: date
    scheduled: list[ScheduledTask] = field(default_factory=list)
    skipped: list[SkippedTask] = field(default_factory=list)

    def total_minutes(self) -> int:
        """Total minutes of all scheduled tasks in the plan."""
        return sum(item.duration_minutes for item in self.scheduled)

    def for_pet(self, pet_name: str) -> list[ScheduledTask]:
        """Return the scheduled tasks for the named pet."""
        return [item for item in self.scheduled if item.pet.name == pet_name]

    def explain(self) -> str:
        """Return a human-readable explanation of why each task was chosen and when."""
        lines = [
            f"Plan for {self.owner.name} on {self.day.isoformat()} "
            f"({self.total_minutes()}/{self.owner.available_minutes} min used, "
            f"window {fmt(self.owner.day_start)}-{fmt(self.owner.day_end)})"
        ]
        if not self.scheduled:
            lines.append("  No tasks scheduled.")
        for item in self.scheduled:
            lines.append(
                f"  {fmt(item.start_time)}-{fmt(item.end_time)}  "
                f"{item.pet.name}: {item.task.title} -- {item.reason}"
            )
        if self.skipped:
            lines.append("Skipped:")
            for item in self.skipped:
                lines.append(f"  {item.pet.name}: {item.task.title} -- {item.reason}")
        return "\n".join(lines)


@dataclass
class _Occurrence:
    """One instance of a task on the day (a frequency-2 task yields two)."""

    pet: Pet
    task: Task
    index: int  # 0-based occurrence number


class Scheduler:
    def __init__(self, owner: Owner) -> None:
        """Create a scheduler for the given owner."""
        self.owner = owner

    # -- retrieving & organizing tasks ---------------------------------------

    def get_tasks(self, pet_name: str | None = None, category: str | None = None,
                  completed: bool | None = None) -> list[tuple[Pet, Task]]:
        """Retrieve tasks across pets, optionally filtered by pet, category, status."""
        return [
            (pet, task) for pet, task in self.owner.all_tasks()
            if (pet_name is None or pet.name == pet_name)
            and (category is None or task.category == category)
            and (completed is None or task.completed == completed)
        ]

    def sort_by_priority(self, items: list[tuple[Pet, Task]]) -> list[tuple[Pet, Task]]:
        """Highest priority first; ties broken by shorter duration, then title."""
        return sorted(items, key=lambda pt: (-pt[1].priority_score(),
                                             pt[1].duration_minutes, pt[1].title))

    def sort_by_time(self, items: list[tuple[Pet, Task]]) -> list[tuple[Pet, Task]]:
        """Tasks with a preferred time first (earliest first), flexible tasks last."""
        return sorted(items, key=lambda pt: (pt[1].preferred_time is None,
                                             pt[1].preferred_time or time.min,
                                             pt[1].title))

    def tasks_by_pet(self) -> dict[str, list[Task]]:
        """Map each pet's name to a copy of its task list."""
        return {pet.name: list(pet.tasks) for pet in self.owner.pets}

    # -- managing tasks ------------------------------------------------------

    def add_task(self, pet_name: str, task: Task) -> None:
        """Add a task to the named pet."""
        self.owner.get_pet(pet_name).add_task(task)

    def remove_task(self, pet_name: str, title: str) -> None:
        """Remove a task from the named pet by title."""
        self.owner.get_pet(pet_name).remove_task(title)

    def mark_task_complete(self, pet_name: str, title: str) -> Task:
        """Mark the named pet's task complete and return it."""
        task = self.owner.get_pet(pet_name).get_task(title)
        task.mark_complete()
        return task

    def reset_day(self) -> None:
        """Start a new day: every task becomes pending again (tasks recur daily)."""
        for _, task in self.owner.all_tasks():
            task.mark_incomplete()

    def summary(self) -> str:
        """Plain-text overview of all pets and their task status."""
        lines = [f"{self.owner.name}'s pets:"]
        for pet in self.owner.pets:
            done = len(pet.completed_tasks())
            lines.append(f"  {pet.name} ({pet.species}) - {done}/{len(pet.tasks)} tasks done")
            for task in pet.tasks:
                lines.append(f"    - {task}")
        return "\n".join(lines)

    # -- building the daily plan --------------------------------------------

    def build_plan(self, day: date | None = None, pets: list[Pet] | None = None) -> DailyPlan:
        """Choose and order tasks for all (or the given) pets within one shared budget.

        Rules:
        - Only task minutes count against available_minutes; idle gaps do not.
        - Tasks are placed greedily in priority order; a task that doesn't fit
          is skipped and the scheduler keeps trying the remaining tasks.
        - A preferred_time is honored if that slot is free and inside the day
          window; otherwise the task moves to the next free slot.
        """
        pets = self.owner.pets if pets is None else pets
        for pet in pets:
            if not self.owner.owns(pet):
                raise ValueError(f"{pet.name} does not belong to {self.owner.name}")

        plan = DailyPlan(owner=self.owner, day=day or date.today())
        occurrences = [
            _Occurrence(pet, task, i)
            for pet in pets
            for task in pet.tasks
            if not task.completed
            for i in range(task.frequency)
        ]

        remaining = self.owner.available_minutes
        booked: list[tuple[int, int]] = []  # (start, end) in minutes

        for occ in self._sort_tasks(occurrences):
            task = occ.task
            if not self._fits_in_time(task, remaining):
                plan.skipped.append(SkippedTask(
                    occ.pet, task,
                    f"needs {task.duration_minutes} min, only {remaining} min left"))
                continue

            earliest, note = self._earliest_start(occ)
            start = self._find_slot(earliest, task.duration_minutes, booked)
            if start is None and earliest > to_minutes(self.owner.day_start):
                # Nothing free after the preferred/spaced time; try the whole day.
                start = self._find_slot(
                    to_minutes(self.owner.day_start), task.duration_minutes, booked)
            if start is None:
                plan.skipped.append(SkippedTask(
                    occ.pet, task, "no free slot left in the day window"))
                continue

            end = start + task.duration_minutes
            booked.append((start, end))
            remaining -= task.duration_minutes
            plan.scheduled.append(ScheduledTask(
                pet=occ.pet,
                task=task,
                start_time=from_minutes(start),
                end_time=from_minutes(end),
                reason=self._reason(occ, start, earliest, note),
            ))

        plan.scheduled.sort(key=lambda item: item.start_time)
        return plan

    # -- helpers ------------------------------------------------------------

    def _sort_tasks(self, occurrences: list[_Occurrence]) -> list[_Occurrence]:
        """Deterministic order: priority, owner-preferred category, fixed-time
        tasks, shorter duration, earlier occurrence, then pet/title."""
        prefs = set(self.owner.preferences)
        return sorted(
            occurrences,
            key=lambda o: (
                -o.task.priority_score(),
                o.task.category not in prefs,
                o.task.preferred_time is None,
                o.task.duration_minutes,
                o.index,
                o.pet.name,
                o.task.title,
            ),
        )

    def _fits_in_time(self, task: Task, remaining: int) -> bool:
        """Return True if the task fits in the remaining minutes."""
        return task.duration_minutes <= remaining

    def _earliest_start(self, occ: _Occurrence) -> tuple[int, str]:
        """Earliest minute this occurrence may start, plus a note for the reason."""
        day_start = to_minutes(self.owner.day_start)
        day_end = to_minutes(self.owner.day_end)
        task = occ.task

        if occ.index == 0 and task.preferred_time is not None:
            preferred = to_minutes(task.preferred_time)
            if preferred < day_start or preferred >= day_end:
                return day_start, (
                    f"preferred {fmt(task.preferred_time)} is outside the day window")
            return preferred, "preferred"

        if task.frequency > 1:
            # Spread repeated occurrences evenly across the day window.
            spacing = (day_end - day_start) // task.frequency
            return day_start + occ.index * spacing, (
                f"occurrence {occ.index + 1} of {task.frequency}")

        return day_start, ""

    def _find_slot(self, earliest: int, duration: int,
                   booked: list[tuple[int, int]]) -> int | None:
        """First start >= earliest where [start, start+duration) is free."""
        day_end = to_minutes(self.owner.day_end)
        candidates = sorted({earliest, *(end for _, end in booked if end > earliest)})
        for start in candidates:
            end = start + duration
            if end > day_end:
                return None
            if all(end <= b_start or start >= b_end for b_start, b_end in booked):
                return start
        return None

    def _reason(self, occ: _Occurrence, start: int, earliest: int, note: str) -> str:
        """Build the explanation string for why a task was placed where it was."""
        task = occ.task
        parts = [f"{task.priority.name.lower()} priority"]
        if task.category in self.owner.preferences:
            parts.append(f"owner prefers '{task.category}'")
        if note == "preferred":
            if start == earliest:
                parts.append(f"at preferred time {fmt(task.preferred_time)}")
            else:
                parts.append(
                    f"preferred {fmt(task.preferred_time)} was taken, moved to {fmt(from_minutes(start))}")
        elif note:
            parts.append(note)
        return "; ".join(parts)
