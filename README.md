# PawPal+ (Module 2 Project)

You are building **PawPal+**, a Streamlit app that helps a pet owner plan care tasks for their pet.

## Scenario

A busy pet owner needs help staying consistent with pet care. They want an assistant that can:

- Track pet care tasks (walks, feeding, meds, enrichment, grooming, etc.)
- Consider constraints (time available, priority, owner preferences)
- Produce a daily plan and explain why it chose that plan

Your job is to design the system first (UML), then implement the logic in Python, then connect it to the Streamlit UI.

## What you will build

Your final app should:

- Let a user enter basic owner + pet info
- Let a user add/edit tasks (duration + priority at minimum)
- Generate a daily schedule/plan based on constraints and priorities
- Display the plan clearly (and ideally explain the reasoning)
- Include tests for the most important scheduling behaviors

## Getting started

### Setup

```bash
python -m venv .venv
source .venv/bin/activate  # Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

### Suggested workflow

1. Read the scenario carefully and identify requirements and edge cases.
2. Draft a UML diagram (classes, attributes, methods, relationships).
3. Convert UML into Python class stubs (no logic yet).
4. Implement scheduling logic in small increments.
5. Add tests to verify key behaviors.
6. Connect your logic to the Streamlit UI in `app.py`.
7. Refine UML so it matches what you actually built.

## 🖥️ Sample Output

Paste a sample of your app's CLI or Streamlit output here so a reader can see what a generated plan looks like:

```
============================================================
Today's Schedule - Wednesday, December 02, 2026
Owner: Jordan  |  Pets: Mochi, Luna
============================================================
07:30-08:00  Mochi  Morning walk   (high priority; owner prefers 'exercise'; at preferred time 07:30)
08:00-08:05  Luna   Feed Luna      (high priority; at preferred time 08:00)
08:15-08:25  Mochi  Breakfast      (high priority; at preferred time 08:15)
12:30-12:40  Luna   Litter box     (medium priority; at preferred time 12:30)
18:00-18:30  Mochi  Evening walk   (medium priority; owner prefers 'exercise'; at preferred time 18:00)
19:30-19:45  Luna   Play session   (low priority; at preferred time 19:30)
------------------------------------------------------------
Total: 100 of 180 available minutes

## 🧪 Testing PawPal+

Run the full test suite from the project root:

```bash
python -m pytest
```

The suite has 82 tests across four files. Every test uses a fixed date instead of `date.today()`, so the results don't change if a run crosses midnight.

| File | What it covers |
|------|----------------|
| [`tests/test_pawpal.py`](tests/test_pawpal.py) | Core checks: marking tasks complete, adding tasks, **sorting** (chronological order, midnight first, flexible tasks last, input not modified), **recurrence** (completing a daily task creates a new task due the next day, no duplicate on double completion, year rollover, one-off tasks don't recur), and **conflict detection** (same-time tasks flagged for the same or different pets, back-to-back tasks not flagged, double-booked schedules flagged) |
| [`tests/test_features.py`](tests/test_features.py) | Filtering by pet and completion status, weekly recurrence and overdue tasks, keeping only the latest completed record, plus more sorting and conflict cases |
| [`tests/test_conflicts.py`](tests/test_conflicts.py) | Overlap detection details: partial overlaps, every overlapping pair reported, input order, and bad times or slots turning into warnings instead of crashes |
| [`tests/test_scheduler.py`](tests/test_scheduler.py) | Plan building: priority vs. preferred times, time budget, spacing out repeated tasks during the day, and per-occurrence completion across days |

Output of a successful run:

```
============================= test session starts =============================
platform win32 -- Python 3.13.6, pytest-9.2.0, pluggy-1.7.0
rootdir: C:\Users\Matthew Wong\Downloads\ai110-module2show-pawpal-starter
plugins: anyio-4.16.0
collected 82 items

tests\test_conflicts.py ...............                                  [ 18%]
tests\test_features.py ....................................              [ 62%]
tests\test_pawpal.py .................                                   [ 82%]
tests\test_scheduler.py ..............                                   [100%]

============================= 82 passed in 0.13s ==============================
```

## 📐 Smarter Scheduling

All scheduling logic lives in [`pawpal_system.py`](pawpal_system.py). Run `python main.py` to see every feature below in the terminal.

| Feature | Method(s) | Notes |
|---------|-----------|-------|
| Task sorting | `Scheduler.sort_by_time()`, `Scheduler.sort_by_priority()` | Earliest preferred time first, flexible tasks last; or highest priority first |
| Filtering | `Scheduler.filter_tasks()`, `Scheduler.get_tasks()` | By pet name and/or completion status; keeps the input order |
| Conflict handling | `Scheduler.conflict_warnings()`, `find_conflicts()`, `find_schedule_conflicts()` | Overlapping times for the same or different pets; returns warnings, never crashes |
| Recurring tasks | `Task.mark_complete()`, `Task.next_occurrence()`, `Pet.complete_task()` | Completing a daily/weekly task creates the next instance (+1 or +7 days) |
| Building the plan | `Scheduler.build_plan()` | Choose by priority within the time budget, pin preferred times, then fill the gaps |

### Sorting

- **`Scheduler.sort_by_time(items)`** orders tasks by preferred time, earliest first. Tasks with no preferred time go last, and tasks at the same time are ordered by priority (highest first), then title. It uses a tuple key with a lambda: `(preferred_time is None, preferred_time or time.min, -priority, title)`. Because `False < True`, timed tasks come before flexible ones.
- **`Scheduler.sort_by_priority(items)`** orders tasks HIGH → MEDIUM → LOW. Among equal priorities, shorter tasks come first, so more of them fit in the time budget.
- Both return a new list and leave the input unchanged.

```python
by_time = scheduler.sort_by_time(scheduler.get_tasks())
```

### Filtering

- **`Scheduler.filter_tasks(items=None, *, pet_name=None, completed=None, category=None, status=None, day=None)`** returns the (pet, task) pairs that match every filter you give it; filters left as `None` are ignored.
  - `pet_name`: case-insensitive, so `"mochi"` matches `Mochi`.
  - `completed=True`: every occurrence done on the day. `completed=False`: due on the day and not yet fully done. A task that a `frequency=2` feed has done only once still counts as not completed.
  - `status`: one or more of `"done"`, `"partial"`, `"pending"`, `"not due"` (from `Task.status_on()`).
  - `items`: an existing list to filter, such as one already sorted by time. Its order is kept.
- **`Scheduler.get_tasks(...)`** takes the same filters and always starts from all of the owner's tasks.

```python
scheduler.filter_tasks(pet_name="Mochi", completed=False)   # Mochi's unfinished tasks
scheduler.filter_tasks(by_time, pet_name="Luna")            # Luna's tasks, still in time order
```

### Conflict detection

There are two kinds of conflict, and both are reported for one pet or across different pets. The owner can only do one thing at a time.

- **Preferred-time conflicts.** `Scheduler.find_conflicts(day)` finds pending tasks whose preferred time windows overlap, such as two tasks set for 12:30. The schedule still works, because `build_plan` moves one of them, but the owner is warned.
- **Double-booking.** `Scheduler.find_schedule_conflicts(plan)` finds slots in a plan that actually overlap. `build_plan` never double-books, so this mostly matters for plans changed by hand. `DailyPlan.has_conflicts()` wraps the same check.
- **Lightweight warnings.** `Scheduler.conflict_warnings(day, schedule=None)` runs both checks and **always returns a list of warning strings; it never raises.** Each task or slot is checked on its own, so a single bad entry (for example a time saved as `"8am"`) becomes a `Skipped ...` warning, and everything else is still checked. The Streamlit app shows these warnings with `st.warning`.
- **How it works.** The module function `find_overlaps()` does the work for all of these. It uses a sweep line: sort the windows by start time, keep track of the windows that haven't ended yet, and compare each new window only against those. That's O(n log n + conflicts), instead of comparing every pair. A task that ends exactly when another starts (08:00–08:30, then 08:30) is **not** a conflict.
- Each result is a `Conflict` record with `same_pet`, `same_start`, `overlap_minutes`, and `message()`:

```
Conflict: Mochi 'Give meds' (12:30-12:35) is at the same time as Luna 'Litter box' (12:30-12:40) -- owner can't do both
Double-booked: Mochi 'Brush coat' (07:30-07:45) is at the same time as Mochi 'Morning walk' (07:30-08:00) -- same pet
```

`detect_conflicts()` and `check_schedule()` return the same messages, but without the per-entry crash protection.

### Recurring tasks

- Each `Task` has a `recurrence` of `"daily"` (default), `"weekly"`, or `"once"`, an optional `due_date`, and a `frequency` (how many times per day, such as feeding twice).
- **`Task.mark_complete(day)`** counts one occurrence. When it finishes the day's last occurrence of a daily or weekly task, **`Task.next_occurrence()`** creates a **new `Task` instance** using `dataclasses.replace`. The new instance has the same settings, no completions, and `due_date = day + timedelta(days=1)` (daily) or `+7` (weekly). The finished instance is marked `superseded` and links to the new one through `next_instance`. One-off tasks don't create a new instance.
- **`Pet.complete_task(title, day)`** does the above and adds the new instance to the pet. `Scheduler.mark_task_complete()` calls it. Each task keeps only its latest completed instance as a record, so the task list doesn't grow every day.
- **`Task.is_due_on(day)`** decides whether a task belongs on a day's plan. A weekly task that was missed stays due until it's done, and its next date is counted from the day it was actually done. Completing a task before it's due raises `ValueError`.

```python
done = scheduler.mark_task_complete("Mochi", "Evening walk")
done.next_instance.due_date        # tomorrow
```

### Building the plan

**`Scheduler.build_plan(day)`** builds one plan per day for all of an owner's pets, sharing one time budget. It runs three passes:

1. **Choose:** walk the tasks in priority order and keep each one that fits in the remaining `available_minutes`.
2. **Pin:** give each task with a preferred time its exact slot, before any flexible task is placed. A high-priority flexible task can't take a lower-priority task's fixed time.
3. **Fill:** put the remaining tasks into the first free slot. Repeated occurrences are spread across the day and always stay in order.

Each scheduled task has a `reason` explaining where it went and why. Tasks that couldn't fit go into `plan.skipped` with a reason, and any conflicts go into `plan.warnings`.

## 📸 Demo Walkthrough

Describe your app in numbered steps so a reader can follow along without watching a video:

1. <!-- Describe this step -->
2. <!-- Describe this step -->
3. <!-- Describe this step -->
4. <!-- Describe this step -->
5. <!-- Add more steps as needed -->

**Screenshot or video** *(optional)*: <!-- Insert a screenshot or link to a demo video here -->
