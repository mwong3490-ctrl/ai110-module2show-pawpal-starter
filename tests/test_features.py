"""Tests for sorting by time, filtering, recurring tasks, and conflict detection."""

import os
import sys
from datetime import date, time, timedelta

import pytest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from pawpal_system import Owner, Pet, Priority, Scheduler, Task

DAY = date(2026, 12, 2)  # a Wednesday


@pytest.fixture
def scheduler():
    owner = Owner(name="Jordan", available_minutes=300)
    mochi = Pet(name="Mochi", species="dog")
    luna = Pet(name="Luna", species="cat")
    owner.add_pet(mochi)
    owner.add_pet(luna)
    mochi.add_task(Task("Evening walk", 30, Priority.MEDIUM, preferred_time="18:00"))
    mochi.add_task(Task("Brush", 15, Priority.LOW))
    mochi.add_task(Task("Morning walk", 30, Priority.HIGH, preferred_time="07:30"))
    luna.add_task(Task("Feed Luna", 5, Priority.HIGH, preferred_time="12:00"))
    luna.add_task(Task("Litter box", 10, Priority.LOW, preferred_time="12:00"))
    return Scheduler(owner)


def titles(items):
    return [task.title for _, task in items]


# -- Sorting by time ----------------------------------------------------------

def test_sort_by_time_orders_earliest_first_and_flexible_last(scheduler):
    ordered = scheduler.sort_by_time(scheduler.get_tasks())

    assert titles(ordered) == [
        "Morning walk", "Feed Luna", "Litter box", "Evening walk", "Brush"]


def test_sort_by_time_breaks_ties_by_priority(scheduler):
    ordered = scheduler.sort_by_time(scheduler.get_tasks(pet_name="Luna"))

    # Both at 12:00 -- the HIGH priority one comes first.
    assert titles(ordered) == ["Feed Luna", "Litter box"]


def test_sort_by_time_on_empty_list():
    assert Scheduler(Owner("A", 60)).sort_by_time([]) == []


# -- Filtering by pet and status ----------------------------------------------

def test_filter_by_pet(scheduler):
    assert set(titles(scheduler.get_tasks(pet_name="Luna"))) == {"Feed Luna", "Litter box"}
    assert scheduler.get_tasks(pet_name="Nobody") == []


def test_filter_by_completed(scheduler):
    scheduler.mark_task_complete("Mochi", "Brush", DAY)

    assert titles(scheduler.get_tasks(completed=True, day=DAY)) == ["Brush"]
    assert "Brush" not in titles(scheduler.get_tasks(completed=False, day=DAY))


def test_filter_by_status_and_pet_combined(scheduler):
    pet = scheduler.owner.get_pet("Mochi")
    pet.add_task(Task("Feed", 10, Priority.HIGH, frequency=2))
    scheduler.mark_task_complete("Mochi", "Feed", DAY)
    scheduler.mark_task_complete("Mochi", "Brush", DAY)

    assert titles(scheduler.get_tasks(pet_name="Mochi", status="partial", day=DAY)) == ["Feed"]
    assert titles(scheduler.get_tasks(pet_name="Mochi", status="done", day=DAY)) == ["Brush"]
    to_do = scheduler.get_tasks(pet_name="Mochi", status=["pending", "partial"], day=DAY)
    assert set(titles(to_do)) == {"Evening walk", "Morning walk", "Feed"}


def test_filter_not_due_excludes_future_weekly_tasks(scheduler):
    scheduler.add_task("Luna", Task("Nail trim", 15, Priority.MEDIUM,
                                    recurrence="weekly", due_date=DAY + timedelta(days=3)))

    assert titles(scheduler.get_tasks(status="not due", day=DAY)) == ["Nail trim"]
    assert "Nail trim" not in titles(scheduler.get_tasks(status="pending", day=DAY))


# -- Recurring tasks ----------------------------------------------------------

def test_completing_daily_task_returns_new_instance_due_tomorrow():
    task = Task("Walk", 30, Priority.HIGH, category="exercise", preferred_time="07:30")
    nxt = task.mark_complete(DAY)

    assert nxt is not None and nxt is not task
    assert nxt.due_date == DAY + timedelta(days=1)
    # The new instance is a fresh, pending copy of the same task...
    assert (nxt.title, nxt.duration_minutes, nxt.priority, nxt.category,
            nxt.preferred_time) == ("Walk", 30, Priority.HIGH, "exercise", time(7, 30))
    assert nxt.completed_count == 0 and nxt.last_completed is None
    # ...and the original stays as the record of today's completion.
    assert task.status_on(DAY) == "done"
    assert task.superseded and task.next_instance is nxt
    assert not task.is_due_on(DAY + timedelta(days=1))


def test_weekly_next_instance_not_due_until_seven_days_later():
    task = Task("Bath", 30, Priority.MEDIUM, recurrence="weekly")
    nxt = task.mark_complete(DAY)

    assert nxt.due_date == DAY + timedelta(days=7)
    assert nxt.recurrence == "weekly"
    assert not any(nxt.is_due_on(DAY + timedelta(days=n)) for n in range(0, 7))
    assert nxt.is_due_on(DAY + timedelta(days=7))


def test_overdue_weekly_task_next_date_counts_from_completion():
    task = Task("Bath", 30, Priority.MEDIUM, recurrence="weekly", due_date=DAY)

    assert task.is_due_on(DAY + timedelta(days=3))
    nxt = task.mark_complete(DAY + timedelta(days=3))
    assert nxt.due_date == DAY + timedelta(days=10)  # 7 days after it was done


def test_new_instance_only_after_last_occurrence_of_the_day():
    task = Task("Feed", 10, Priority.HIGH, frequency=2)

    assert task.mark_complete(DAY) is None          # 1 of 2
    nxt = task.mark_complete(DAY)                   # 2 of 2
    assert nxt is not None and nxt.due_date == DAY + timedelta(days=1)
    assert task.mark_complete(DAY) is None          # extra click: no second copy


def test_once_task_creates_no_new_instance():
    task = Task("Vet visit", 60, Priority.HIGH, recurrence="once")

    assert task.mark_complete(DAY) is None
    assert task.status_on(DAY) == "done"
    assert not task.is_due_on(DAY + timedelta(days=1))


def test_pet_complete_task_adds_next_instance_to_pet():
    pet = Pet("Mochi", "dog")
    pet.add_task(Task("Walk", 30, Priority.HIGH))
    original = pet.get_task("Walk")

    nxt = pet.complete_task("Walk", DAY)

    assert len(pet.tasks) == 2
    assert pet.tasks[1] is nxt
    assert pet.get_task("Walk") is nxt  # lookups find the current instance
    assert original.status_on(DAY) == "done"


def test_scheduler_mark_complete_creates_next_instance(scheduler):
    done = scheduler.mark_task_complete("Mochi", "Morning walk", DAY)
    current = scheduler.owner.get_pet("Mochi").get_task("Morning walk")

    assert current is done.next_instance
    assert current.due_date == DAY + timedelta(days=1)


def test_history_is_trimmed_to_latest_completion():
    pet = Pet("Mochi", "dog")
    pet.add_task(Task("Walk", 30, Priority.HIGH))
    for n in range(5):
        pet.complete_task("Walk", DAY + timedelta(days=n))

    walks = [t for t in pet.tasks if t.title == "Walk"]
    assert len(walks) == 2  # yesterday's record + the next instance
    assert walks[0].last_completed == DAY + timedelta(days=4)
    assert walks[1].due_date == DAY + timedelta(days=5)


def test_next_instance_appears_in_filters_only_when_due(scheduler):
    scheduler.mark_task_complete("Mochi", "Brush", DAY)

    today_titles = titles(scheduler.filter_tasks(pet_name="Mochi", day=DAY))
    assert today_titles.count("Brush") == 2  # done record + tomorrow's (not due)
    assert "Brush" not in titles(scheduler.filter_tasks(completed=False, day=DAY))

    tomorrow = DAY + timedelta(days=1)
    tomorrow_brush = [t for _, t in scheduler.filter_tasks(day=tomorrow) if t.title == "Brush"]
    assert len(tomorrow_brush) == 1 and tomorrow_brush[0].status_on(tomorrow) == "pending"


def test_duplicate_title_still_rejected_alongside_history():
    pet = Pet("Mochi", "dog")
    pet.add_task(Task("Walk", 30, Priority.HIGH))
    pet.complete_task("Walk", DAY)

    with pytest.raises(ValueError):
        pet.add_task(Task("Walk", 20, Priority.LOW))


def test_reset_day_removes_created_instance():
    pet_scheduler = Scheduler(Owner("Jordan", 60))
    pet_scheduler.owner.add_pet(Pet("Mochi", "dog"))
    pet_scheduler.add_task("Mochi", Task("Walk", 30, Priority.HIGH))
    pet_scheduler.mark_task_complete("Mochi", "Walk", DAY)

    pet_scheduler.reset_day()

    tasks = pet_scheduler.owner.get_pet("Mochi").tasks
    assert len(tasks) == 1
    assert tasks[0].completed_count == 0 and not tasks[0].superseded


def test_remove_task_also_removes_history():
    pet = Pet("Mochi", "dog")
    pet.add_task(Task("Walk", 30, Priority.HIGH))
    pet.complete_task("Walk", DAY)
    pet.remove_task("Walk")

    assert pet.tasks == []


def test_plan_skips_tasks_that_are_not_due(scheduler):
    scheduler.add_task("Mochi", Task("Bath", 30, Priority.HIGH, recurrence="weekly"))
    scheduler.mark_task_complete("Mochi", "Bath", DAY)

    tomorrow = scheduler.build_plan(DAY + timedelta(days=1))
    next_week = scheduler.build_plan(DAY + timedelta(days=7))

    assert "Bath" not in [item.task.title for item in tomorrow.scheduled]
    assert "Bath" in [item.task.title for item in next_week.scheduled]


def test_due_date_accepts_iso_string_and_rejects_bad_recurrence():
    assert Task("A", 5, Priority.LOW, due_date="2026-12-25").due_date == date(2026, 12, 25)
    with pytest.raises(ValueError):
        Task("A", 5, Priority.LOW, recurrence="monthly")


# -- Conflict detection -------------------------------------------------------

def test_detects_conflict_between_two_pets_at_same_time(scheduler):
    warnings = scheduler.detect_conflicts(DAY)

    assert len(warnings) == 1
    assert "Feed Luna" in warnings[0] and "Litter box" in warnings[0]
    assert "same pet" in warnings[0]


def test_detects_partial_overlap_across_pets():
    owner = Owner("Jordan", 120)
    dog, cat = Pet("Mochi", "dog"), Pet("Luna", "cat")
    owner.add_pet(dog)
    owner.add_pet(cat)
    dog.add_task(Task("Walk", 30, Priority.HIGH, preferred_time="08:00"))
    cat.add_task(Task("Feed", 5, Priority.HIGH, preferred_time="08:20"))

    warnings = Scheduler(owner).detect_conflicts(DAY)

    assert warnings == ["Conflict: Mochi 'Walk' (08:00-08:30) overlaps "
                        "Luna 'Feed' (08:20-08:25) -- owner can't do both"]


def test_back_to_back_tasks_are_not_a_conflict():
    owner = Owner("Jordan", 120)
    pet = Pet("Mochi", "dog")
    owner.add_pet(pet)
    pet.add_task(Task("Walk", 30, Priority.HIGH, preferred_time="08:00"))
    pet.add_task(Task("Feed", 10, Priority.HIGH, preferred_time="08:30"))

    assert Scheduler(owner).detect_conflicts(DAY) == []


def test_three_way_overlap_reports_every_pair():
    owner = Owner("Jordan", 120)
    pet = Pet("Mochi", "dog")
    owner.add_pet(pet)
    for title in ("A", "B", "C"):
        pet.add_task(Task(title, 30, Priority.LOW, preferred_time="09:00"))

    assert len(Scheduler(owner).detect_conflicts(DAY)) == 3


def test_completed_and_not_due_tasks_do_not_conflict(scheduler):
    scheduler.mark_task_complete("Luna", "Litter box", DAY)
    assert scheduler.detect_conflicts(DAY) == []


def test_conflicts_appear_as_plan_warnings_without_crashing(scheduler):
    plan = scheduler.build_plan(DAY)

    assert len(plan.warnings) == 1
    assert "Warnings:" in plan.explain()
    # Both conflicting tasks are still scheduled -- one is just moved.
    scheduled = [item.task.title for item in plan.scheduled]
    assert "Feed Luna" in scheduled and "Litter box" in scheduled


def test_no_pets_means_no_conflicts():
    assert Scheduler(Owner("A", 60)).detect_conflicts(DAY) == []


# -- filter_tasks -------------------------------------------------------------

def test_filter_tasks_by_pet_name_only(scheduler):
    assert set(titles(scheduler.filter_tasks(pet_name="Luna"))) == {"Feed Luna", "Litter box"}


def test_filter_tasks_pet_name_is_case_insensitive(scheduler):
    assert titles(scheduler.filter_tasks(pet_name="  luna ")) == \
        titles(scheduler.filter_tasks(pet_name="Luna"))


def test_filter_tasks_by_completion_only(scheduler):
    scheduler.mark_task_complete("Luna", "Feed Luna", DAY)

    assert titles(scheduler.filter_tasks(completed=True, day=DAY)) == ["Feed Luna"]
    assert len(scheduler.filter_tasks(completed=False, day=DAY)) == 4


def test_filter_tasks_by_pet_and_completion(scheduler):
    scheduler.mark_task_complete("Mochi", "Brush", DAY)

    unfinished = scheduler.filter_tasks(pet_name="Mochi", completed=False, day=DAY)
    assert set(titles(unfinished)) == {"Morning walk", "Evening walk"}


def test_filter_tasks_with_no_filters_returns_everything(scheduler):
    assert len(scheduler.filter_tasks()) == 5


def test_filter_tasks_preserves_order_of_given_list(scheduler):
    by_time = scheduler.sort_by_time(scheduler.get_tasks())

    assert titles(scheduler.filter_tasks(by_time, pet_name="Mochi")) == [
        "Morning walk", "Evening walk", "Brush"]


def test_filter_tasks_unknown_pet_or_empty_list(scheduler):
    assert scheduler.filter_tasks(pet_name="Nobody") == []
    assert scheduler.filter_tasks([], completed=False) == []


def test_cannot_complete_next_instance_before_it_is_due(scheduler):
    scheduler.mark_task_complete("Mochi", "Morning walk", DAY)

    with pytest.raises(ValueError, match="isn't due until"):
        scheduler.mark_task_complete("Mochi", "Morning walk", DAY)

    # Tomorrow it can be completed normally.
    scheduler.mark_task_complete("Mochi", "Morning walk", DAY + timedelta(days=1))
