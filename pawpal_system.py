"""PawPal+ backend: owners, pets, care tasks, and daily scheduling.

The Scheduler builds ONE DailyPlan per owner per day, covering all of the
owner's pets, so the owner's available minutes and timeline are shared
across pets instead of being double-counted.
"""

from __future__ import annotations

from dataclasses import dataclass, field, replace
from datetime import date, time, timedelta
from enum import Enum

# Days until a recurring task is due again after it's fully done (0 = never).
RECURRENCE_DAYS = {"daily": 1, "weekly": 7, "once": 0}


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
    description: str = ""
    recurrence: str = "daily"  # "daily", "weekly", or "once"
    due_date: date | str | None = None  # first day the task is due; None = now
    # Completion is tracked per occurrence and stamped with the day it happened,
    # so a task completed yesterday automatically counts as pending today.
    completed_count: int = 0
    last_completed: date | None = None
    # Set when a daily/weekly task is finished and a new instance has been
    # created for its next occurrence; this instance is then a record of what
    # was done that day and is no longer scheduled.
    superseded: bool = False
    next_instance: Task | None = field(default=None, repr=False, compare=False)

    def __post_init__(self) -> None:
        """Validate fields and parse preferred_time / due_date strings."""
        if self.duration_minutes <= 0:
            raise ValueError(f"Task '{self.title}': duration must be positive")
        if self.frequency < 1:
            raise ValueError(f"Task '{self.title}': frequency must be >= 1")
        if self.recurrence not in RECURRENCE_DAYS:
            raise ValueError(f"Task '{self.title}': recurrence must be one of "
                             f"{', '.join(RECURRENCE_DAYS)}")
        if self.preferred_time is not None:
            self.preferred_time = parse_time(self.preferred_time)
        if isinstance(self.due_date, str):
            self.due_date = date.fromisoformat(self.due_date)

    def priority_score(self) -> int:
        """Return a numeric score used to rank tasks (higher = more important)."""
        return self.priority.value

    def completions_on(self, day: date | None = None) -> int:
        """How many occurrences were completed on the given day (default today)."""
        day = day or date.today()
        return self.completed_count if self.last_completed == day else 0

    def remaining_on(self, day: date | None = None) -> int:
        """How many occurrences are still pending on the given day."""
        return self.frequency - self.completions_on(day)

    def is_complete(self, day: date | None = None) -> bool:
        """True once every occurrence for the given day has been completed."""
        return self.remaining_on(day) == 0

    @property
    def completed(self) -> bool:
        """True if all of today's occurrences are done."""
        return self.is_complete()

    def is_due_on(self, day: date | None = None) -> bool:
        """True if the task belongs on the given day's plan.

        A task is due from its due_date onward, so a missed weekly task stays
        due (overdue) until it is done. Once an instance is finished for good
        (a one-off task, or a recurring one that handed over to its next
        instance) it only belongs to the day it was completed.
        """
        day = day or date.today()
        if self.due_date is not None and day < self.due_date:
            return False
        if self.is_finished():
            return day == self.last_completed  # still shown as done that day
        return True

    def is_finished(self) -> bool:
        """True if this instance will never be due again: a completed one-off
        task, or a recurring task replaced by its next instance."""
        if self.superseded:
            return True
        return (self.recurrence == "once" and self.last_completed is not None
                and self.is_complete(self.last_completed))

    def is_visible_on(self, day: date | None = None) -> bool:
        """False for old finished instances, which only matter on the day they
        were completed; keeps task lists from filling up with history."""
        return not self.is_finished() or self.last_completed == (day or date.today())

    def next_occurrence(self, completed_on: date) -> Task | None:
        """A fresh, pending copy of this task due on its next date, or None
        for a one-off task. Daily = completed_on + 1 day, weekly = + 7 days,
        so an overdue task's next date counts from when it was really done."""
        interval = RECURRENCE_DAYS[self.recurrence]
        if not interval:
            return None
        return replace(self, due_date=completed_on + timedelta(days=interval),
                       completed_count=0, last_completed=None,
                       superseded=False, next_instance=None)

    def status_on(self, day: date | None = None) -> str:
        """One of "done", "partial", "pending", or "not due" for the given day."""
        done = self.completions_on(day)
        if done == self.frequency:
            return "done"
        if not self.is_due_on(day):
            return "not due"
        return "partial" if done else "pending"

    def mark_complete(self, day: date | None = None) -> Task | None:
        """Record one completed occurrence on the given day (default today).

        When that finishes the day's last occurrence of a daily or weekly
        task, a new Task instance is created for the next occurrence and
        returned; this instance is marked superseded. Otherwise returns None.
        Use Pet.complete_task to have the new instance added automatically.
        """
        day = day or date.today()
        if self.is_finished():
            return None  # already handed over; don't create a second successor
        if not self.is_due_on(day):
            raise ValueError(f"'{self.title}' isn't due until {self.due_date.isoformat()}")
        self.completed_count = min(self.completions_on(day) + 1, self.frequency)
        self.last_completed = day
        if not self.is_complete(day):
            return None
        nxt = self.next_occurrence(day)
        if nxt is not None:
            self.superseded = True
            self.next_instance = nxt
        return nxt

    def mark_incomplete(self) -> None:
        """Clear all completions so every occurrence is pending again. Does not
        remove a next instance that was created; Pet.reopen_task does that."""
        self.completed_count = 0
        self.last_completed = None
        self.superseded = False
        self.next_instance = None

    def __str__(self) -> str:
        """Return a one-line, human-readable summary of the task."""
        when = fmt(self.preferred_time) if self.preferred_time else "any time"
        done = self.completions_on()
        status = self.status_on()
        if status == "partial":
            status = f"{done}/{self.frequency} done"
        elif status == "not due" and self.due_date is not None:
            status = f"due {self.due_date.isoformat()}"
        repeat = f", x{self.frequency}/day" if self.frequency > 1 else ""
        if self.recurrence != "daily":
            repeat += f", {self.recurrence}"
        return (f"{self.title} ({self.duration_minutes} min, {self.priority.name.lower()}, "
                f"{when}{repeat}) [{status}]")


@dataclass
class Pet:
    name: str
    species: str
    age: int | None = None
    tasks: list[Task] = field(default_factory=list)

    def add_task(self, task: Task) -> None:
        """Add a task to this pet, rejecting duplicate titles among current
        (non-superseded) tasks."""
        if any(t.title == task.title and not t.superseded for t in self.tasks):
            raise ValueError(f"{self.name} already has a task titled '{task.title}'")
        self.tasks.append(task)

    def get_task(self, title: str) -> Task:
        """Return the current instance of the titled task, or raise KeyError.
        Superseded instances (completed history) are skipped."""
        for task in self.tasks:
            if task.title == title and not task.superseded:
                return task
        raise KeyError(f"{self.name} has no task titled '{title}'")

    def remove_task(self, title: str) -> None:
        """Remove the titled task, including its completed history."""
        self.get_task(title)  # raises KeyError if missing
        self.tasks = [t for t in self.tasks if t.title != title]

    def complete_task(self, title: str, day: date | None = None) -> Task | None:
        """Mark one occurrence of the titled task done.

        If that finishes a daily/weekly task for the day, its next instance is
        added to this pet and returned (else None). Only the latest completed
        instance is kept as history, so the list doesn't grow every day.
        """
        task = self.get_task(title)
        nxt = task.mark_complete(day)
        if nxt is not None:
            self.tasks = [t for t in self.tasks
                          if not (t.title == title and t.superseded and t is not task)]
            self.tasks.insert(self._index_of(task) + 1, nxt)
        return nxt

    def reopen_task(self, task: Task) -> None:
        """Undo all completions of this instance, removing any next instance
        it created, so it becomes the current task again."""
        if task.next_instance is not None:
            self.tasks = [t for t in self.tasks if t is not task.next_instance]
        task.mark_incomplete()

    def _index_of(self, task: Task) -> int:
        """Position of this exact task object in the list (identity, not ==)."""
        return next(i for i, t in enumerate(self.tasks) if t is task)

    def pending_tasks(self, day: date | None = None) -> list[Task]:
        """Tasks due on the day (default today) that are not yet completed."""
        return [t for t in self.tasks if t.is_due_on(day) and not t.is_complete(day)]

    def completed_tasks(self, day: date | None = None) -> list[Task]:
        """Tasks completed on the day (default today)."""
        return [t for t in self.tasks if t.is_complete(day)]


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

    def pending_tasks(self, day: date | None = None) -> list[tuple[Pet, Task]]:
        """Every task due and not yet completed on the day, paired with its pet."""
        return [(pet, task) for pet in self.pets for task in pet.pending_tasks(day)]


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
    warnings: list[str] = field(default_factory=list)  # e.g. preferred-time conflicts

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
        if self.warnings:
            lines.append("Warnings:")
            lines.extend(f"  {warning}" for warning in self.warnings)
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
                  completed: bool | None = None, status: str | list[str] | None = None,
                  day: date | None = None) -> list[tuple[Pet, Task]]:
        """Retrieve tasks across pets, optionally filtered.

        - pet_name / category: exact match.
        - completed: True = all of the day's occurrences done, False = not.
        - status: one or more of "done", "partial", "pending", "not due"
          (see Task.status_on); e.g. ["pending", "partial"] = still to do.
        - day: the day that completed/status are judged against (default today).
        """
        return self.filter_tasks(self.owner.all_tasks(), pet_name=pet_name,
                                 category=category, completed=completed,
                                 status=status, day=day)

    def filter_tasks(self, items: list[tuple[Pet, Task]] | None = None, *,
                     pet_name: str | None = None, completed: bool | None = None,
                     category: str | None = None, status: str | list[str] | None = None,
                     day: date | None = None) -> list[tuple[Pet, Task]]:
        """Filter (pet, task) pairs by pet name and/or completion status.

        items defaults to every task the owner has, but can be any list of
        (pet, task) pairs -- e.g. one already sorted with sort_by_time -- and
        its order is preserved. Filters left as None are ignored, so
        filter_tasks(pet_name="Mochi", completed=False) means "Mochi's
        unfinished tasks". Pet names match case-insensitively.

        completed=True: every occurrence done on the day.
        completed=False: due on the day and not yet fully done (a task not
        due yet, like tomorrow's next instance, is neither).
        Old completed instances from earlier days are always left out.
        """
        items = self.owner.all_tasks() if items is None else items
        day = day or date.today()
        wanted_pet = pet_name.strip().casefold() if pet_name is not None else None
        statuses = {status} if isinstance(status, str) else set(status or ())
        return [
            (pet, task) for pet, task in items
            if task.is_visible_on(day)
            and (wanted_pet is None or pet.name.casefold() == wanted_pet)
            and (category is None or task.category == category)
            and (completed is None or (task.is_complete(day) if completed
                                       else task.is_due_on(day) and not task.is_complete(day)))
            and (not statuses or task.status_on(day) in statuses)
        ]

    def sort_by_priority(self, items: list[tuple[Pet, Task]]) -> list[tuple[Pet, Task]]:
        """Highest priority first; ties broken by shorter duration, then title."""
        return sorted(items, key=lambda pt: (-pt[1].priority_score(),
                                             pt[1].duration_minutes, pt[1].title))

    def sort_by_time(self, items: list[tuple[Pet, Task]]) -> list[tuple[Pet, Task]]:
        """Tasks with a preferred time first (earliest first), flexible tasks last.
        Tasks at the same time are ordered by priority (highest first), then title."""
        return sorted(items, key=lambda pt: (pt[1].preferred_time is None,
                                             pt[1].preferred_time or time.min,
                                             -pt[1].priority_score(),
                                             pt[1].title))

    def detect_conflicts(self, day: date | None = None,
                         pets: list[Pet] | None = None) -> list[str]:
        """Warn about pending tasks whose preferred time windows overlap.

        Never raises: returns one human-readable warning per overlapping pair,
        across the same or different pets. Only the first occurrence of each
        task has a preferred time, so only that occurrence is checked.
        Sweep line: sort windows by start, keep the ones still open, and
        compare each new window only against those, O(n log n + conflicts).
        """
        day = day or date.today()
        pets = self.owner.pets if pets is None else pets
        windows = sorted([
            (to_minutes(task.preferred_time),
             to_minutes(task.preferred_time) + task.duration_minutes, pet, task)
            for pet in pets
            for task in pet.tasks
            if task.preferred_time is not None
            and task.is_due_on(day)
            and task.completions_on(day) == 0
        ], key=lambda w: (w[0], w[1], w[2].name, w[3].title))

        warnings: list[str] = []
        open_windows: list[tuple[int, int, Pet, Task]] = []
        for window in windows:
            start = window[0]
            open_windows = [w for w in open_windows if w[1] > start]
            for other in open_windows:
                warnings.append(self._conflict_message(other, window))
            open_windows.append(window)
        return warnings

    @staticmethod
    def _conflict_message(a: tuple[int, int, Pet, Task],
                          b: tuple[int, int, Pet, Task]) -> str:
        """Describe two overlapping preferred-time windows."""
        def describe(w: tuple[int, int, Pet, Task]) -> str:
            return (f"{w[2].name} '{w[3].title}' "
                    f"({fmt(from_minutes(w[0]))}-{fmt(from_minutes(min(w[1], 24 * 60 - 1)))})")
        scope = "same pet" if a[2] is b[2] else "owner can't do both"
        return f"Conflict: {describe(a)} overlaps {describe(b)} -- {scope}"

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

    def mark_task_complete(self, pet_name: str, title: str,
                           day: date | None = None) -> Task:
        """Record one completed occurrence of the named pet's task and return
        the instance that was completed. If that finished a daily/weekly task,
        its new next-occurrence instance is now on the pet (also available as
        the returned task's next_instance)."""
        pet = self.owner.get_pet(pet_name)
        task = pet.get_task(title)
        pet.complete_task(title, day)
        return task

    def reset_day(self) -> None:
        """Clear all completions now, removing any next-occurrence instances
        they created. Not required between days: completions are date-stamped,
        and finished recurring tasks have already handed over to a new instance."""
        for pet in self.owner.pets:
            for task in [t for t in pet.tasks if t.superseded]:
                pet.reopen_task(task)
            for task in pet.tasks:
                task.mark_incomplete()

    def summary(self, day: date | None = None) -> str:
        """Plain-text overview of all pets and their task status."""
        lines = [f"{self.owner.name}'s pets:"]
        for pet in self.owner.pets:
            visible = [t for t in pet.tasks if t.is_visible_on(day)]
            done = len(pet.completed_tasks(day))
            lines.append(f"  {pet.name} ({pet.species}) - {done}/{len(visible)} tasks done")
            for task in visible:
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
            if task.is_due_on(plan.day)
            for i in range(task.completions_on(plan.day), task.frequency)
        ]
        plan.warnings = self.detect_conflicts(plan.day, pets)

        # Pass 1 -- choose: walk in priority order and keep what fits the budget.
        remaining = self.owner.available_minutes
        chosen: list[tuple[_Occurrence, int, str]] = []  # (occ, earliest, note)
        for occ in self._sort_tasks(occurrences):
            task = occ.task
            if not self._fits_in_time(task, remaining):
                plan.skipped.append(SkippedTask(
                    occ.pet, task,
                    f"needs {task.duration_minutes} min, only {remaining} min left"))
                continue
            remaining -= task.duration_minutes
            earliest, note = self._earliest_start(occ)
            chosen.append((occ, earliest, note))

        booked: list[tuple[int, int]] = []  # (start, end) in minutes
        pinned: dict[int, int] = {}  # id(occ) -> start minute

        # Pass 2 -- pin: give each fixed-time task its exact preferred slot
        # before any flexible task can claim it (higher priority wins ties).
        day_end = to_minutes(self.owner.day_end)
        for occ, earliest, note in chosen:
            if note != "preferred":
                continue
            end = earliest + occ.task.duration_minutes
            if end <= day_end and self._is_free(earliest, end, booked):
                booked.append((earliest, end))
                pinned[id(occ)] = earliest

        # Pass 3 -- fill: place everything else into the remaining free time.
        # A repeated task's occurrence never starts before the previous one ends.
        prev_end: dict[tuple[int, int], int] = {}  # (id(pet), id(task)) -> end
        for occ, earliest, note in chosen:
            task = occ.task
            key = (id(occ.pet), id(task))
            start = pinned.get(id(occ))
            if start is None:
                floor = prev_end.get(key, to_minutes(self.owner.day_start))
                earliest = max(earliest, floor)
                start = self._find_slot(earliest, task.duration_minutes, booked)
                if start is None and earliest > floor:
                    # Nothing free after the preferred/spaced time; try earlier.
                    start = self._find_slot(floor, task.duration_minutes, booked)
                if start is None:
                    plan.skipped.append(SkippedTask(
                        occ.pet, task, "no free slot left in the day window"))
                    continue
                booked.append((start, start + task.duration_minutes))

            prev_end[key] = start + task.duration_minutes
            plan.scheduled.append(ScheduledTask(
                pet=occ.pet,
                task=task,
                start_time=from_minutes(start),
                end_time=from_minutes(start + task.duration_minutes),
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

        anchor, note = day_start, ""
        if task.preferred_time is not None:
            preferred = to_minutes(task.preferred_time)
            if day_start <= preferred < day_end:
                anchor, note = preferred, "preferred"
            else:
                note = f"preferred {fmt(task.preferred_time)} is outside the day window"

        if occ.index == 0:
            return anchor, note

        # Later occurrences are spread evenly between the first one and the end
        # of the day, so they always come after it (e.g. 18:00 then 19:00, never
        # 14:00 then 18:00).
        spacing = (day_end - anchor) // task.frequency
        return anchor + occ.index * spacing, (
            f"occurrence {occ.index + 1} of {task.frequency}")

    @staticmethod
    def _is_free(start: int, end: int, booked: list[tuple[int, int]]) -> bool:
        """True if [start, end) overlaps none of the booked intervals."""
        return all(end <= b_start or start >= b_end for b_start, b_end in booked)

    def _find_slot(self, earliest: int, duration: int,
                   booked: list[tuple[int, int]]) -> int | None:
        """First start >= earliest where [start, start+duration) is free."""
        day_end = to_minutes(self.owner.day_end)
        candidates = sorted({earliest, *(end for _, end in booked if end > earliest)})
        for start in candidates:
            end = start + duration
            if end > day_end:
                return None
            if self._is_free(start, end, booked):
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
