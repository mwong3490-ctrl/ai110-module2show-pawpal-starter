"""Tests for scheduling fixes: fixed-time protection, repeated-task ordering,
per-occurrence completion, and automatic daily reset."""

import os
import sys
from datetime import date, time, timedelta

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from pawpal_system import Owner, Pet, Priority, Scheduler, Task

DAY = date(2026, 12, 2)


def make_scheduler(*tasks, available=600, start="08:00", end="20:00"):
    owner = Owner(name="Jordan", available_minutes=available, day_start=start, day_end=end)
    pet = Pet(name="Mochi", species="dog")
    for task in tasks:
        pet.add_task(task)
    owner.add_pet(pet)
    return Scheduler(owner)


def starts(plan, title):
    return [item.start_time for item in plan.scheduled if item.task.title == title]


# -- 1. Fixed-time tasks are protected from flexible tasks -------------------

def test_flexible_high_priority_task_does_not_steal_preferred_slot():
    scheduler = make_scheduler(
        Task("Brush coat", 30, Priority.HIGH),                       # flexible
        Task("Breakfast", 10, Priority.MEDIUM, preferred_time="08:00"),
    )
    plan = scheduler.build_plan(DAY)

    assert starts(plan, "Breakfast") == [time(8, 0)]
    assert starts(plan, "Brush coat") == [time(8, 10)]


def test_higher_priority_wins_when_two_tasks_prefer_same_time():
    scheduler = make_scheduler(
        Task("Walk", 30, Priority.LOW, preferred_time="09:00"),
        Task("Meds", 5, Priority.HIGH, preferred_time="09:00"),
    )
    plan = scheduler.build_plan(DAY)

    assert starts(plan, "Meds") == [time(9, 0)]
    assert starts(plan, "Walk") == [time(9, 5)]


def test_budget_still_favors_high_priority_over_fixed_time():
    # Only 30 min: the HIGH flexible task must win the budget even though the
    # LOW task has a preferred time.
    scheduler = make_scheduler(
        Task("Vet meds", 30, Priority.HIGH),
        Task("Play", 20, Priority.LOW, preferred_time="08:00"),
        available=30,
    )
    plan = scheduler.build_plan(DAY)

    assert [item.task.title for item in plan.scheduled] == ["Vet meds"]
    assert [item.task.title for item in plan.skipped] == ["Play"]


# -- 2. Repeated tasks stay in order after a preferred time ------------------

def test_repeated_task_with_late_preferred_time_stays_in_order():
    scheduler = make_scheduler(
        Task("Feed", 10, Priority.HIGH, preferred_time="18:00", frequency=2),
    )
    plan = scheduler.build_plan(DAY)

    times = starts(plan, "Feed")
    assert times[0] == time(18, 0)
    assert len(times) == 2 and times[1] > times[0]
    assert times[1] < time(20, 0)


def test_repeated_task_without_preferred_time_spreads_across_day():
    scheduler = make_scheduler(Task("Feed", 10, Priority.HIGH, frequency=3))
    plan = scheduler.build_plan(DAY)

    assert starts(plan, "Feed") == [time(8, 0), time(12, 0), time(16, 0)]


def test_later_occurrence_never_lands_before_a_displaced_first_one():
    # The 08:00 slot is taken for an hour, so the first Feed moves to 09:00.
    # The second Feed (spaced to 08:30 on paper) must still come after it.
    scheduler = make_scheduler(
        Task("Vet visit", 60, Priority.HIGH, preferred_time="08:00"),
        Task("Feed", 10, Priority.MEDIUM, preferred_time="08:00", frequency=2),
        end="09:30",
    )
    plan = scheduler.build_plan(DAY)

    times = starts(plan, "Feed")
    assert times == sorted(times)
    assert times[0] == time(9, 0)


# -- 3. Completion is tracked per occurrence ---------------------------------

def test_completing_one_occurrence_leaves_the_other_pending():
    task = Task("Feed", 10, Priority.HIGH, frequency=2)
    task.mark_complete(DAY)

    assert task.completions_on(DAY) == 1
    assert task.is_complete(DAY) is False

    task.mark_complete(DAY)
    assert task.is_complete(DAY) is True


def test_completion_count_is_capped_at_frequency():
    task = Task("Feed", 10, Priority.HIGH, frequency=2)
    for _ in range(5):
        task.mark_complete(DAY)

    assert task.completions_on(DAY) == 2


def test_plan_only_schedules_remaining_occurrences():
    scheduler = make_scheduler(Task("Feed", 10, Priority.HIGH, frequency=2))
    scheduler.mark_task_complete("Mochi", "Feed", DAY)
    plan = scheduler.build_plan(DAY)

    assert len(starts(plan, "Feed")) == 1
    assert plan.scheduled[0].reason.endswith("occurrence 2 of 2")


def test_fully_completed_task_is_not_scheduled():
    scheduler = make_scheduler(Task("Walk", 30, Priority.HIGH))
    scheduler.mark_task_complete("Mochi", "Walk", DAY)

    assert scheduler.build_plan(DAY).scheduled == []


# -- 4. Daily recurrence resets automatically --------------------------------

def test_yesterdays_completion_does_not_count_today():
    task = Task("Walk", 30, Priority.HIGH)
    task.mark_complete(DAY - timedelta(days=1))

    assert task.is_complete(DAY - timedelta(days=1)) is True
    assert task.is_complete(DAY) is False


def test_new_day_plan_includes_tasks_done_yesterday_without_reset():
    scheduler = make_scheduler(Task("Walk", 30, Priority.HIGH))
    scheduler.mark_task_complete("Mochi", "Walk", DAY)
    assert scheduler.build_plan(DAY).scheduled == []

    tomorrow = scheduler.build_plan(DAY + timedelta(days=1))
    assert starts(tomorrow, "Walk") == [time(8, 0)]


def test_partial_completion_yesterday_starts_fresh_today():
    task = Task("Feed", 10, Priority.HIGH, frequency=2)
    task.mark_complete(DAY - timedelta(days=1))
    task.mark_complete(DAY)

    assert task.completions_on(DAY) == 1


def test_reset_day_clears_completions():
    scheduler = make_scheduler(Task("Walk", 30, Priority.HIGH))
    scheduler.mark_task_complete("Mochi", "Walk")
    scheduler.reset_day()

    assert scheduler.owner.pets[0].tasks[0].completed is False
