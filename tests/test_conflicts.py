"""Tests for detecting tasks scheduled at the same (or overlapping) times."""

import os
import sys
from datetime import date, time

import pytest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from pawpal_system import (DailyPlan, Owner, Pet, Priority, ScheduledTask, Scheduler,
                           Task)

DAY = date(2026, 12, 2)


@pytest.fixture
def setup():
    owner = Owner("Jordan", 300, day_start="07:00", day_end="21:00")
    mochi, luna = Pet("Mochi", "dog"), Pet("Luna", "cat")
    owner.add_pet(mochi)
    owner.add_pet(luna)
    return Scheduler(owner), mochi, luna


def slot(pet, title, start, end, minutes=None):
    """A ScheduledTask built by hand, as if a plan had been edited."""
    h1, m1 = map(int, start.split(":"))
    h2, m2 = map(int, end.split(":"))
    task = Task(title, minutes or (h2 * 60 + m2) - (h1 * 60 + m1), Priority.MEDIUM)
    return ScheduledTask(pet, task, time(h1, m1), time(h2, m2), reason="manual")


# -- Scheduled-slot conflicts -------------------------------------------------

def test_same_pet_same_start_time_is_detected(setup):
    scheduler, mochi, _ = setup
    items = [slot(mochi, "Walk", "08:00", "08:30"), slot(mochi, "Bath", "08:00", "08:20")]

    conflicts = scheduler.find_schedule_conflicts(items)

    assert len(conflicts) == 1
    c = conflicts[0]
    assert c.same_pet and c.same_start and c.kind == "scheduled"
    assert c.overlap_minutes == 20
    assert scheduler.check_schedule(items) == [
        "Double-booked: Mochi 'Bath' (08:00-08:20) is at the same time as "
        "Mochi 'Walk' (08:00-08:30) -- same pet"]


def test_different_pets_same_time_is_detected(setup):
    scheduler, mochi, luna = setup
    items = [slot(mochi, "Walk", "08:00", "08:30"), slot(luna, "Feed", "08:00", "08:05")]

    [conflict] = scheduler.find_schedule_conflicts(items)

    assert not conflict.same_pet
    assert "owner can't do both" in conflict.message()


def test_partial_overlap_is_detected(setup):
    scheduler, mochi, luna = setup
    items = [slot(mochi, "Walk", "08:00", "08:30"), slot(luna, "Feed", "08:20", "08:35")]

    [conflict] = scheduler.find_schedule_conflicts(items)

    assert not conflict.same_start
    assert conflict.overlap_minutes == 10
    assert " overlaps " in conflict.message()


def test_back_to_back_slots_are_fine(setup):
    scheduler, mochi, luna = setup
    items = [slot(mochi, "Walk", "08:00", "08:30"), slot(luna, "Feed", "08:30", "08:35")]

    assert scheduler.find_schedule_conflicts(items) == []


def test_every_overlapping_pair_is_reported(setup):
    scheduler, mochi, luna = setup
    items = [slot(mochi, "A", "09:00", "10:00"),
             slot(luna, "B", "09:15", "09:30"),
             slot(mochi, "C", "09:45", "10:15"),
             slot(luna, "D", "12:00", "12:10")]  # no overlap with anything

    pairs = {frozenset((c.task_a.title, c.task_b.title))
             for c in scheduler.find_schedule_conflicts(items)}

    assert pairs == {frozenset("AB"), frozenset("AC")}


def test_input_order_does_not_matter(setup):
    scheduler, mochi, luna = setup
    items = [slot(luna, "Late", "18:00", "18:30"), slot(mochi, "Walk", "08:00", "08:30"),
             slot(luna, "Feed", "08:10", "08:15")]

    assert len(scheduler.find_schedule_conflicts(items)) == 1
    assert len(scheduler.find_schedule_conflicts(list(reversed(items)))) == 1


def test_empty_schedule_has_no_conflicts(setup):
    scheduler, _, _ = setup
    assert scheduler.find_schedule_conflicts([]) == []


def test_daily_plan_reports_its_own_conflicts(setup):
    scheduler, mochi, luna = setup
    plan = DailyPlan(scheduler.owner, DAY, scheduled=[
        slot(mochi, "Walk", "08:00", "08:30"), slot(luna, "Feed", "08:00", "08:05")])

    assert plan.has_conflicts()
    assert len(scheduler.check_schedule(plan)) == 1


# -- build_plan output is conflict-free ----------------------------------------

def test_built_plan_never_double_books_clashing_preferred_times(setup):
    scheduler, mochi, luna = setup
    # Everything wants 08:00, across both pets.
    mochi.add_task(Task("Walk", 30, Priority.HIGH, preferred_time="08:00"))
    mochi.add_task(Task("Meds", 5, Priority.HIGH, preferred_time="08:00"))
    luna.add_task(Task("Feed", 5, Priority.HIGH, preferred_time="08:00"))
    luna.add_task(Task("Play", 15, Priority.LOW, preferred_time="08:10", frequency=2))

    plan = scheduler.build_plan(DAY)

    # The preferred times clash (warned about up front)...
    assert len(scheduler.find_conflicts(DAY)) > 0
    # ...but the plan the scheduler produced has no double-booking.
    assert len(plan.scheduled) == 5
    assert not plan.has_conflicts()
    assert not any(w.startswith("Double-booked") for w in plan.warnings)


def test_preferred_and_scheduled_conflicts_are_labelled_differently(setup):
    scheduler, mochi, luna = setup
    mochi.add_task(Task("Walk", 30, Priority.HIGH, preferred_time="08:00"))
    luna.add_task(Task("Feed", 5, Priority.HIGH, preferred_time="08:00"))

    [preferred] = scheduler.find_conflicts(DAY)
    assert preferred.kind == "preferred"
    assert preferred.message().startswith("Conflict:")
    assert "is at the same time as" in preferred.message()


# -- Lightweight, never-crashing warnings --------------------------------------

def test_conflict_warnings_returns_messages_for_both_kinds(setup):
    scheduler, mochi, luna = setup
    mochi.add_task(Task("Walk", 30, Priority.HIGH, preferred_time="08:00"))
    luna.add_task(Task("Feed", 5, Priority.HIGH, preferred_time="08:10"))
    edited = [slot(mochi, "A", "09:00", "09:30"), slot(luna, "B", "09:00", "09:05")]

    warnings = scheduler.conflict_warnings(DAY, edited)

    assert len(warnings) == 2
    assert warnings[0].startswith("Conflict:")
    assert warnings[1].startswith("Double-booked:")
    assert all(isinstance(w, str) for w in warnings)


def test_conflict_warnings_empty_when_nothing_clashes(setup):
    scheduler, mochi, _ = setup
    mochi.add_task(Task("Walk", 30, Priority.HIGH, preferred_time="08:00"))

    assert scheduler.conflict_warnings(DAY) == []
    assert scheduler.conflict_warnings(DAY, scheduler.build_plan(DAY)) == []


def test_bad_preferred_time_becomes_a_warning_not_a_crash(setup):
    scheduler, mochi, luna = setup
    mochi.add_task(Task("Walk", 30, Priority.HIGH, preferred_time="08:00"))
    luna.add_task(Task("Feed", 5, Priority.HIGH, preferred_time="08:10"))
    broken = Task("Meds", 5, Priority.HIGH)
    broken.preferred_time = "8am"  # bypasses validation, like corrupted data
    mochi.tasks.append(broken)

    warnings = scheduler.conflict_warnings(DAY)  # must not raise

    assert any("Skipped Mochi 'Meds'" in w for w in warnings)
    # The valid tasks were still checked.
    assert any(w.startswith("Conflict:") and "Walk" in w and "Feed" in w for w in warnings)


def test_bad_scheduled_slots_become_warnings_not_crashes(setup):
    scheduler, mochi, luna = setup
    backwards = slot(mochi, "Backwards", "09:00", "09:30")
    backwards.start_time, backwards.end_time = backwards.end_time, backwards.start_time
    string_time = slot(luna, "Stringy", "10:00", "10:10")
    string_time.start_time = "10:00"
    items = [backwards, string_time, "not a slot at all",
             slot(mochi, "Walk", "08:00", "08:30"), slot(luna, "Feed", "08:15", "08:20")]

    warnings = scheduler.conflict_warnings(DAY, items)  # must not raise

    assert sum(w.startswith("Skipped scheduled") for w in warnings) == 3
    assert any("ends before it starts" in w for w in warnings)
    assert any(w.startswith("Double-booked:") and "Walk" in w for w in warnings)


def test_conflict_warnings_with_no_pets(setup):
    scheduler, _, _ = setup
    assert scheduler.conflict_warnings(DAY, []) == []
