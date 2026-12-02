"""Demo script: build an owner with pets and tasks, then print today's schedule."""

from datetime import date

from pawpal_system import Owner, Pet, Priority, Scheduler, Task, fmt


def main() -> None:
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

    mochi.add_task(Task("Morning walk", 30, Priority.HIGH,
                        category="exercise", preferred_time="07:30"))
    mochi.add_task(Task("Breakfast", 10, Priority.HIGH,
                        category="feeding", preferred_time="08:15"))
    mochi.add_task(Task("Evening walk", 30, Priority.MEDIUM,
                        category="exercise", preferred_time="18:00"))
    luna.add_task(Task("Feed Luna", 5, Priority.HIGH,
                       category="feeding", preferred_time="08:00"))
    luna.add_task(Task("Litter box", 10, Priority.MEDIUM,
                       category="hygiene", preferred_time="12:30"))
    luna.add_task(Task("Play session", 15, Priority.LOW,
                       category="enrichment", preferred_time="19:30"))

    plan = Scheduler(owner).build_plan(day=date.today())

    print("=" * 60)
    print(f"Today's Schedule - {plan.day.strftime('%A, %B %d, %Y')}")
    print(f"Owner: {owner.name}  |  Pets: {', '.join(p.name for p in owner.pets)}")
    print("=" * 60)
    for item in plan.scheduled:
        print(f"{fmt(item.start_time)}-{fmt(item.end_time)}  "
              f"{item.pet.name:<6} {item.task.title:<14} ({item.reason})")
    if plan.skipped:
        print("\nSkipped:")
        for item in plan.skipped:
            print(f"  {item.pet.name}: {item.task.title} -- {item.reason}")
    print("-" * 60)
    print(f"Total: {plan.total_minutes()} of {owner.available_minutes} available minutes")


if __name__ == "__main__":
    main()
