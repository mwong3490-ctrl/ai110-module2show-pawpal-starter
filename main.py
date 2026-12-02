"""Demo script: build an owner with pets and tasks, print today's schedule, and
show the sorting and filtering methods working on tasks added out of order."""

from datetime import date, timedelta

from pawpal_system import Owner, Pet, Priority, Scheduler, Task, fmt


def section(title: str) -> None:
    """Print a section heading."""
    print(f"\n--- {title} ---")


def show(items) -> None:
    """Print (pet, task) pairs one per line, or a note if there are none."""
    if not items:
        print("  (none)")
    for pet, task in items:
        print(f"  {pet.name:<6} {task}")


def main() -> None:
    today = date.today()
    owner = Owner(
        name="Jordan",
        available_minutes=180,
        day_start="07:00",
        day_end="21:00",
        preferences=["exercise"],
    )

    mochi = Pet(name="Mochi", species="dog", age=3)
    luna = Pet(name="Luna", species="cat", age=5)
    owner.add_pet(mochi)
    owner.add_pet(luna)

    # Tasks are deliberately added OUT of time order (evening first, flexible
    # tasks mixed in) so the sorting output below shows real reordering.
    mochi.add_task(Task("Evening walk", 30, Priority.MEDIUM,
                        category="exercise", preferred_time="18:00"))
    luna.add_task(Task("Play session", 15, Priority.LOW,
                       category="enrichment", preferred_time="19:30"))
    mochi.add_task(Task("Brush coat", 15, Priority.LOW, category="grooming"))
    luna.add_task(Task("Litter box", 10, Priority.MEDIUM,
                       category="hygiene", preferred_time="12:30"))
    mochi.add_task(Task("Breakfast", 10, Priority.HIGH,
                        category="feeding", preferred_time="08:15"))
    luna.add_task(Task("Feed Luna", 5, Priority.HIGH, category="feeding",
                       preferred_time="08:00", frequency=2))
    mochi.add_task(Task("Morning walk", 30, Priority.HIGH,
                        category="exercise", preferred_time="07:30"))
    # Weekly task whose preferred time clashes with Mochi's breakfast.
    luna.add_task(Task("Brush Luna", 15, Priority.LOW, category="grooming",
                       preferred_time="08:10", recurrence="weekly"))

    scheduler = Scheduler(owner)

    # -- Today's schedule ----------------------------------------------------
    plan = scheduler.build_plan(day=today)
    print("=" * 60)
    print(f"Today's Schedule - {plan.day.strftime('%A, %B %d, %Y')}")
    print(f"Owner: {owner.name}  |  Pets: {', '.join(p.name for p in owner.pets)}")
    print("=" * 60)
    for item in plan.scheduled:
        print(f"{fmt(item.start_time)}-{fmt(item.end_time)}  "
              f"{item.pet.name:<6} {item.task.title:<14} ({item.reason})")
    if plan.warnings:
        print("\nWarnings:")
        for warning in plan.warnings:
            print(f"  ! {warning}")
    if plan.skipped:
        print("\nSkipped:")
        for item in plan.skipped:
            print(f"  {item.pet.name}: {item.task.title} -- {item.reason}")
    print("-" * 60)
    print(f"Total: {plan.total_minutes()} of {owner.available_minutes} available minutes")

    # -- Sorting -------------------------------------------------------------
    section("Tasks in the order they were added")
    show(scheduler.get_tasks())

    section("Sorted by time (flexible tasks last)")
    by_time = scheduler.sort_by_time(scheduler.get_tasks())
    show(by_time)

    section("Sorted by priority (ties: shorter first)")
    show(scheduler.sort_by_priority(scheduler.get_tasks()))

    # -- Filtering -----------------------------------------------------------
    # Complete a few things so the status filters have something to show.
    scheduler.mark_task_complete("Mochi", "Morning walk", today)
    scheduler.mark_task_complete("Mochi", "Breakfast", today)
    scheduler.mark_task_complete("Luna", "Feed Luna", today)  # 1 of 2 feeds

    section("Filter: pet_name='Luna'")
    show(scheduler.filter_tasks(pet_name="Luna", day=today))

    section("Filter: completed=True")
    show(scheduler.filter_tasks(completed=True, day=today))

    section("Filter: completed=False (Feed Luna is only 1/2 done)")
    show(scheduler.filter_tasks(completed=False, day=today))

    section("Filter: pet_name='mochi', completed=False (case-insensitive)")
    show(scheduler.filter_tasks(pet_name="mochi", completed=False, day=today))

    section("Sorted by time, then filtered to Mochi (order kept)")
    show(scheduler.filter_tasks(by_time, pet_name="Mochi", day=today))

    # -- Recurring tasks -----------------------------------------------------
    section("Recurring: completing creates the next instance")
    for pet_name, title in [("Mochi", "Evening walk"), ("Luna", "Feed Luna"),
                            ("Luna", "Brush Luna")]:
        done = scheduler.mark_task_complete(pet_name, title, today)
        nxt = done.next_instance
        after = f"next instance due {nxt.due_date}" if nxt else "no new instance yet"
        print(f"  {pet_name}: {title:<13} -> {done.status_on(today)}; {after}")

    section("All of Luna's tasks after completing (record + next instances)")
    show(scheduler.filter_tasks(pet_name="Luna", day=today))

    tomorrow = today + timedelta(days=1)
    section(f"Tomorrow's plan ({tomorrow}) picks up the new daily instances")
    for item in scheduler.build_plan(day=tomorrow).scheduled:
        print(f"  {fmt(item.start_time)}-{fmt(item.end_time)}  "
              f"{item.pet.name:<6} {item.task.title}")


if __name__ == "__main__":
    main()
