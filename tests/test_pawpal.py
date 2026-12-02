"""Core tests for the PawPal+ backend: basics, sorting, recurrence, and conflicts."""

import os
import sys
from datetime import date, time, timedelta

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from pawpal_system import Owner, Pet, Priority, ScheduledTask, Scheduler, Task

DAY = date(2026, 12, 2)  # fixed date so tests don't depend on date.today()


def make_scheduler(*pets):
    """Build a Scheduler for an owner with the given pets."""
    owner = Owner(name="Jordan", available_minutes=600)
    for pet in pets:
        owner.add_pet(pet)
    return Scheduler(owner)


# -- Basics --------------------------------------------------------------------

def test_mark_complete_changes_status():
    task = Task(title="Morning walk", duration_minutes=30, priority=Priority.HIGH)
    assert task.is_complete(DAY) is False

    task.mark_complete(DAY)

    assert task.is_complete(DAY) is True


def test_add_task_increases_pet_task_count():
    pet = Pet(name="Mochi", species="dog")
    assert len(pet.tasks) == 0

    pet.add_task(Task(title="Feed", duration_minutes=10, priority=Priority.MEDIUM))

    assert len(pet.tasks) == 1


# -- Sorting correctness -------------------------------------------------------

def test_sort_by_time_returns_tasks_in_chronological_order():
    pet = Pet(name="Mochi", species="dog")
    # Added out of order on purpose.
    pet.add_task(Task("Dinner", 10, Priority.MEDIUM, preferred_time="18:00"))
    pet.add_task(Task("Breakfast", 10, Priority.MEDIUM, preferred_time="07:00"))
    pet.add_task(Task("Lunch walk", 20, Priority.LOW, preferred_time="12:30"))
    scheduler = make_scheduler(pet)

    ordered = scheduler.sort_by_time(scheduler.get_tasks())

    assert [t.title for _, t in ordered] == ["Breakfast", "Lunch walk", "Dinner"]
    times = [t.preferred_time for _, t in ordered]
    assert times == sorted(times)


def test_sort_by_time_puts_flexible_tasks_last_and_handles_midnight():
    pet = Pet(name="Mochi", species="dog")
    pet.add_task(Task("Brush", 15, Priority.HIGH))  # no preferred time
    pet.add_task(Task("Early meds", 5, Priority.HIGH, preferred_time="06:00"))
    pet.add_task(Task("Midnight meds", 5, Priority.HIGH, preferred_time="00:00"))
    scheduler = make_scheduler(pet)

    ordered = scheduler.sort_by_time(scheduler.get_tasks())

    assert [t.title for _, t in ordered] == ["Midnight meds", "Early meds", "Brush"]


def test_sort_by_time_does_not_modify_input():
    pet = Pet(name="Mochi", species="dog")
    pet.add_task(Task("B", 10, Priority.LOW, preferred_time="09:00"))
    pet.add_task(Task("A", 10, Priority.LOW, preferred_time="08:00"))
    scheduler = make_scheduler(pet)
    items = scheduler.get_tasks()
    before = list(items)

    scheduler.sort_by_time(items)

    assert items == before


def test_built_plan_is_in_chronological_order():
    pet = Pet(name="Mochi", species="dog")
    pet.add_task(Task("Evening walk", 30, Priority.LOW, preferred_time="18:00"))
    pet.add_task(Task("Morning walk", 30, Priority.HIGH, preferred_time="08:00"))
    pet.add_task(Task("Play", 20, Priority.MEDIUM))
    scheduler = make_scheduler(pet)

    plan = scheduler.build_plan(DAY)

    starts = [item.start_time for item in plan.scheduled]
    assert len(starts) == 3
    assert starts == sorted(starts)


# -- Recurrence logic ----------------------------------------------------------

def test_completing_daily_task_creates_new_task_for_next_day():
    pet = Pet(name="Mochi", species="dog")
    pet.add_task(Task("Feed", 10, Priority.HIGH, preferred_time="08:00",
                      recurrence="daily"))

    nxt = pet.complete_task("Feed", DAY)

    assert nxt is not None
    assert nxt in pet.tasks
    assert nxt.due_date == DAY + timedelta(days=1)
    assert nxt.completed_count == 0
    # Same settings carried over to the new task.
    assert (nxt.title, nxt.duration_minutes, nxt.priority, nxt.preferred_time) == (
        "Feed", 10, Priority.HIGH, time(8, 0))
    # Not due today, due tomorrow.
    assert not nxt.is_due_on(DAY)
    assert nxt.is_due_on(DAY + timedelta(days=1))


def test_completed_daily_task_is_done_today_and_pending_tomorrow():
    pet = Pet(name="Mochi", species="dog")
    pet.add_task(Task("Feed", 10, Priority.HIGH))

    pet.complete_task("Feed", DAY)

    assert pet.pending_tasks(DAY) == []
    assert [t.title for t in pet.pending_tasks(DAY + timedelta(days=1))] == ["Feed"]


def test_completing_twice_does_not_create_duplicate_next_task():
    task = Task("Feed", 10, Priority.HIGH)

    first = task.mark_complete(DAY)
    second = task.mark_complete(DAY)

    assert first is not None
    assert second is None


def test_daily_recurrence_crosses_year_boundary():
    task = Task("Feed", 10, Priority.HIGH)

    assert task.mark_complete(date(2026, 12, 31)).due_date == date(2027, 1, 1)


def test_once_task_does_not_recur():
    pet = Pet(name="Mochi", species="dog")
    pet.add_task(Task("Vet visit", 60, Priority.HIGH, recurrence="once"))

    assert pet.complete_task("Vet visit", DAY) is None
    assert not pet.get_task("Vet visit").is_due_on(DAY + timedelta(days=1))


# -- Conflict detection --------------------------------------------------------

def test_scheduler_flags_duplicate_times_for_different_pets():
    mochi = Pet(name="Mochi", species="dog")
    luna = Pet(name="Luna", species="cat")
    mochi.add_task(Task("Walk", 30, Priority.HIGH, preferred_time="08:00"))
    luna.add_task(Task("Feed Luna", 10, Priority.HIGH, preferred_time="08:00"))
    scheduler = make_scheduler(mochi, luna)

    conflicts = scheduler.find_conflicts(DAY)

    assert len(conflicts) == 1
    assert {conflicts[0].task_a.title, conflicts[0].task_b.title} == {"Walk", "Feed Luna"}
    assert len(scheduler.detect_conflicts(DAY)) == 1


def test_scheduler_flags_duplicate_times_for_same_pet():
    pet = Pet(name="Mochi", species="dog")
    pet.add_task(Task("Walk", 30, Priority.HIGH, preferred_time="08:00"))
    pet.add_task(Task("Meds", 5, Priority.HIGH, preferred_time="08:00"))
    scheduler = make_scheduler(pet)

    conflicts = scheduler.find_conflicts(DAY)

    assert len(conflicts) == 1
    assert conflicts[0].same_pet


def test_back_to_back_times_are_not_flagged():
    pet = Pet(name="Mochi", species="dog")
    pet.add_task(Task("Walk", 30, Priority.HIGH, preferred_time="08:00"))
    pet.add_task(Task("Meds", 5, Priority.HIGH, preferred_time="08:30"))
    scheduler = make_scheduler(pet)

    assert scheduler.find_conflicts(DAY) == []


def test_completed_task_no_longer_conflicts():
    pet = Pet(name="Mochi", species="dog")
    pet.add_task(Task("Walk", 30, Priority.HIGH, preferred_time="08:00"))
    pet.add_task(Task("Meds", 5, Priority.HIGH, preferred_time="08:00"))
    scheduler = make_scheduler(pet)

    pet.complete_task("Meds", DAY)

    assert scheduler.find_conflicts(DAY) == []


def test_double_booked_schedule_is_flagged():
    pet = Pet(name="Mochi", species="dog")
    walk = Task("Walk", 30, Priority.HIGH)
    meds = Task("Meds", 5, Priority.HIGH)
    scheduler = make_scheduler(pet)
    schedule = [
        ScheduledTask(pet, walk, time(9, 0), time(9, 30), "manual"),
        ScheduledTask(pet, meds, time(9, 0), time(9, 5), "manual"),
    ]

    warnings = scheduler.check_schedule(schedule)

    assert len(warnings) == 1
    assert "Walk" in warnings[0] and "Meds" in warnings[0]


def test_built_plan_does_not_double_book_clashing_tasks():
    mochi = Pet(name="Mochi", species="dog")
    luna = Pet(name="Luna", species="cat")
    mochi.add_task(Task("Walk", 30, Priority.HIGH, preferred_time="08:00"))
    luna.add_task(Task("Feed Luna", 10, Priority.MEDIUM, preferred_time="08:00"))
    scheduler = make_scheduler(mochi, luna)

    plan = scheduler.build_plan(DAY)

    assert scheduler.find_schedule_conflicts(plan) == []
    assert plan.warnings  # the preferred-time clash is still reported
