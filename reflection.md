# PawPal+ Project Reflection

## 1. System Design

**a. Initial design**

- Briefly describe your initial UML design.
- What classes did you include, and what responsibilities did you assign to each?
I included Task, Pet, Owner,Scheduled Task, Scheduler, Daily Plan, and Priority
**b. Design changes**

- Did your design change during implementation?
- If yes, describe at least one change and why you made it.

Yes. After reviewing the first draft, I found some logic bottlenecks and missing relationships, and I changed the design to fix them:

1. **One plan per owner instead of one per pet.** `Scheduler.build_plan(pet)` became `build_plan(day, pets=None)`, which schedules every pet's tasks into a single `DailyPlan`. In the old design, each pet's plan used the owner's full `available_minutes`. That meant two pets could get double the owner's real time, and their tasks could overlap on the timeline. Now all pets share one time budget and one timeline.
2. **Plans and scheduled tasks record who they belong to.** `DailyPlan` now has `owner` and `day` instead of `pet`. `ScheduledTask` now has a `pet` field, so a combined plan can still say which pet each task is for. I added `DailyPlan.for_pet()` to get one pet's tasks.
3. **Times are `datetime.time` instead of `"HH:MM"` strings.** Doing math on strings causes bugs (for example, `"9:00" > "10:00"` when compared as strings). Strings are still accepted when creating objects and are converted automatically.
4. **Added `Owner.day_end`.** The owner now has a time window (`day_start` to `day_end`) as well as a total number of minutes. A task's `preferred_time` is used only if that slot is free and inside the window. Otherwise the task moves to the next free slot, and its reason explains why. Only time spent on tasks counts against `available_minutes`; gaps between tasks don't.
5. **Priority sorting is explicit and always gives the same result.** `Priority` now uses integer values (1–3), so priorities can be compared directly. Ties are broken in this order: owner-preferred category, then tasks with a fixed time, then shorter duration, then pet name or title. The greedy scheduler skips a task that doesn't fit and keeps trying the rest of the list.
6. **`Owner.preferences` is now used.** It lists preferred task categories, and tasks in those categories rank higher when priorities are tied.
7. **The scheduler checks pet ownership.** `build_plan` raises an error if it's given a pet that isn't in `owner.pets`.
8. **Added the `SkippedTask` class.** Skipped tasks now record which pet they're for and why they were skipped (not enough minutes left, or no free slot).
9. **Lookups are unique and failures are clear.** Duplicate pet names or task titles are rejected. `get_pet` and the new `get_task` raise `KeyError` when the name isn't found, and `remove_task` does the same.
10. **Added `Task.frequency` and `Task.completed`.** A task can repeat during the day (for example, feeding twice). Repeats are spread out across the day window, and completed tasks are not scheduled. I also added validation: duration must be positive, frequency must be at least 1, and available minutes can't be negative.

I updated `diagrams/uml.mmd` to match these changes.

---

## 2. Scheduling Logic and Tradeoffs

**a. Constraints and priorities**

- What constraints does your scheduler consider (for example: time, priority, preferences)?
- How did you decide which constraints mattered most?
My constraints prioritized time above all the other categories this resulted in less accurate results for some test and I had to rerun the tests. I decided based on what I thought a user would want the most
**b. Tradeoffs**

- Describe one tradeoff your scheduler makes.
- Why is that tradeoff reasonable for this scenario?

The algorithm is less readable for humans but it's faster I think it's reasonable for this scenario because it makes it more convenient for the user

## 3. AI Collaboration

**a. How you used AI**

- How did you use AI tools during this project (for example: design brainstorming, debugging, refactoring)?
- What kinds of prompts or questions were most helpful?
I used AI to refactor and help brainstorm the design
**b. Judgment and verification**

- Describe one moment where you did not accept an AI suggestion as-is.
- How did you evaluate or verify what the AI suggested?
The AI made a suggestion that went against the design philosophy I was working with I evaluated the decision by trying to think about how it would affect the codes reflection of my goals
---

## 4. Testing and Verification

**a. What you tested**

- What behaviors did you test?
- Why were these tests important?
Basic operations and sorting by time are important because basic operations make sure the program works and I wanted time to be prioritized
**b. Confidence**

- How confident are you that your scheduler works correctly?
- What edge cases would you test next if you had more time?
I'm confident that the scheduler works properly. I would probably test if someone missed a task if I had more time
---

## 5. Reflection

**a. What went well**

- What part of this project are you most satisfied with?
The scheduler works
**b. What you would improve**

- If you had another iteration, what would you improve or redesign?
I would probably try to improve the UI and accuracy
**c. Key takeaway**

- What is one important thing you learned about designing systems or working with AI on this project?
One important thing I learned about designing systems was about how important it is to make sure the components of the system mesh together and don't impede each other