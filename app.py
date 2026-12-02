from datetime import time

import streamlit as st

from pawpal_system import Owner, Pet, Priority, Scheduler, Task

st.set_page_config(page_title="PawPal+", page_icon="🐾", layout="centered")

st.title("🐾 PawPal+")

st.caption(
    "Plan care for all of your pets in one shared daily schedule. Tasks are sorted by "
    "time or priority, clashing times are flagged, and recurring tasks roll over "
    "automatically when you mark them done."
)

st.divider()

PRIORITY_MAP = {"low": Priority.LOW, "medium": Priority.MEDIUM, "high": Priority.HIGH}
PRIORITY_LABEL = {Priority.HIGH: "🔴 High", Priority.MEDIUM: "🟠 Medium", Priority.LOW: "🟢 Low"}
STATUS_LABEL = {"pending": "⏳ Pending", "partial": "🟡 Partly done",
                "done": "✅ Done", "not due": "📅 Not due"}


def fmt_minutes(minutes: int) -> str:
    """Format minutes since midnight as HH:MM."""
    return f"{minutes // 60:02d}:{minutes % 60:02d}"

# The Owner (with its pets and their tasks) lives in session_state so it
# survives Streamlit's top-to-bottom rerun on every interaction.
if "owner" not in st.session_state:
    st.session_state.owner = Owner(name="Jordan", available_minutes=120)
if "plan" not in st.session_state:
    st.session_state.plan = None

owner: Owner = st.session_state.owner
scheduler = Scheduler(owner)

# --- Owner -----------------------------------------------------------------
st.subheader("Owner")
owner.name = st.text_input("Owner name", value=owner.name) or "Owner"
minutes = int(st.number_input(
    "Time available today (minutes)", min_value=0, max_value=720,
    value=owner.available_minutes,
))
if minutes != owner.available_minutes:
    owner.available_minutes = minutes
    st.session_state.plan = None  # old plan used the old time budget

# --- Add a pet ---------------------------------------------------------------
st.subheader("Add a Pet")
pcol1, pcol2, pcol3 = st.columns(3)
with pcol1:
    new_pet_name = st.text_input("Pet name", value="Mochi")
with pcol2:
    new_species = st.selectbox("Species", ["dog", "cat", "other"])
with pcol3:
    new_age = st.number_input("Age (years)", min_value=0, max_value=40, value=3)

if st.button("Add pet"):
    name = new_pet_name.strip()
    if not name:
        st.error("Pet name can't be empty.")
    else:
        try:
            owner.add_pet(Pet(name=name, species=new_species, age=int(new_age)))
            st.session_state.plan = None
            st.success(f"Added {name}.")
        except ValueError as err:
            st.error(str(err))

if owner.pets:
    st.table([
        {"Pet": p.name, "Species": p.species, "Age": p.age, "Tasks": len(p.tasks)}
        for p in owner.pets
    ])
else:
    st.info("No pets yet. Add one above.")

st.divider()

# --- Schedule a task -------------------------------------------------------
st.subheader("Schedule a Task")

if not owner.pets:
    st.caption("Add a pet first, then give it tasks.")
else:
    task_pet = st.selectbox("For pet", [p.name for p in owner.pets])
    col1, col2, col3 = st.columns(3)
    with col1:
        task_title = st.text_input("Task title", value="Morning walk")
    with col2:
        duration = st.number_input("Duration (minutes)", min_value=1, max_value=240, value=20)
    with col3:
        priority = st.selectbox("Priority", ["low", "medium", "high"], index=2)
    col4, col5, col6 = st.columns(3)
    with col4:
        has_time = st.checkbox("Preferred time?")
        preferred = st.time_input("At", value=time(8, 0), disabled=not has_time)
    with col5:
        recurrence = st.selectbox("Repeats", ["daily", "weekly", "once"])
    with col6:
        frequency = st.number_input("Times per day", min_value=1, max_value=6, value=1)

    if st.button("Add task"):
        title = task_title.strip()
        if not title:
            st.error("Task title can't be empty.")
        else:
            try:
                scheduler.add_task(task_pet, Task(
                    title=title,
                    duration_minutes=int(duration),
                    priority=PRIORITY_MAP[priority],
                    preferred_time=preferred if has_time else None,
                    recurrence=recurrence,
                    frequency=int(frequency),
                ))
                st.session_state.plan = None
                st.success(f"Added '{title}' for {task_pet}.")
            except ValueError as err:
                st.error(str(err))

    if scheduler.get_tasks():
        # --- Conflict check (Scheduler.find_conflicts) ---------------------------
        st.markdown("#### Time conflicts")
        conflicts = scheduler.find_conflicts()
        if conflicts:
            st.warning(
                f"⚠️ {len(conflicts)} pair(s) of tasks want overlapping times. When you "
                "build the schedule, the lower-priority task will be moved to the next "
                "free slot. To avoid that, change one of the preferred times."
            )
            st.table([
                {
                    "Task 1": f"{c.pet_a.name}: {c.task_a.title}",
                    "Time 1": f"{fmt_minutes(c.start_a)}-{fmt_minutes(c.end_a)}",
                    "Task 2": f"{c.pet_b.name}: {c.task_b.title}",
                    "Time 2": f"{fmt_minutes(c.start_b)}-{fmt_minutes(c.end_b)}",
                    "Overlap": f"{c.overlap_minutes} min",
                    "Who": "Same pet" if c.same_pet else "Different pets",
                }
                for c in conflicts
            ])
        else:
            st.success("✅ No time conflicts. No two tasks want the same time.")

        # Catches bad data (e.g. an unreadable time) without crashing the page.
        for warning in scheduler.conflict_warnings():
            if warning.startswith("Skipped"):
                st.warning(warning)

        # --- Task list (Scheduler.get_tasks + sort_by_time / sort_by_priority) ---
        st.markdown("#### Current tasks")
        to_do_count = len(scheduler.get_tasks(status=["pending", "partial"]))
        done_count = len(scheduler.get_tasks(status="done"))
        later_count = len(scheduler.get_tasks(status="not due"))
        mcol1, mcol2, mcol3 = st.columns(3)
        mcol1.metric("To do today", to_do_count)
        mcol2.metric("Done today", done_count)
        mcol3.metric("Coming up", later_count)

        fcol1, fcol2, fcol3 = st.columns(3)
        with fcol1:
            pet_filter = st.selectbox("Pet", ["All pets"] + [p.name for p in owner.pets])
        with fcol2:
            status_filter = st.multiselect(
                "Status", ["pending", "partial", "done", "not due"],
                default=["pending", "partial", "done"])
        with fcol3:
            sort_mode = st.radio("Sort by", ["time", "priority"], horizontal=True)

        filtered = scheduler.get_tasks(
            pet_name=None if pet_filter == "All pets" else pet_filter,
            status=status_filter or None,
        )
        sort = scheduler.sort_by_time if sort_mode == "time" else scheduler.sort_by_priority
        shown = sort(filtered)
        if shown:
            st.caption(
                f"Showing {len(shown)} task(s), "
                + ("earliest preferred time first; flexible tasks last."
                   if sort_mode == "time" else "highest priority first; shorter tasks break ties.")
            )
            st.table([
                {
                    "Time": task.preferred_time.strftime("%H:%M") if task.preferred_time else "Flexible",
                    "Pet": pet.name,
                    "Task": task.title,
                    "Minutes": task.duration_minutes,
                    "Priority": PRIORITY_LABEL[task.priority],
                    "Repeats": (f"{task.recurrence} ×{task.frequency}"
                                if task.frequency > 1 else task.recurrence),
                    "Status": STATUS_LABEL[task.status_on()],
                    "Due": task.due_date.strftime("%b %d") if task.due_date else "Today",
                }
                for pet, task in shown
            ])
        else:
            st.info("No tasks match these filters.")

        to_do = scheduler.get_tasks(status=["pending", "partial"])
        if to_do:
            labels = {f"{pet.name}: {task.title}": (pet.name, task.title) for pet, task in to_do}
            done_col1, done_col2 = st.columns([3, 1])
            with done_col1:
                choice = st.selectbox("Mark one occurrence done", list(labels))
            with done_col2:
                st.write("")
                if st.button("Done"):
                    pet_name, title = labels[choice]
                    nxt = scheduler.mark_task_complete(pet_name, title).next_instance
                    st.session_state.plan = None
                    st.session_state.flash = (
                        f"Marked '{title}' done. Next one is due {nxt.due_date:%b %d}."
                        if nxt is not None else f"Marked one occurrence of '{title}' done."
                    )
                    st.rerun()
        else:
            st.success("🎉 Everything due today is done.")

        if "flash" in st.session_state:
            st.success(st.session_state.pop("flash"))
    else:
        st.info("No tasks yet. Add one above.")

st.divider()

# --- Build schedule --------------------------------------------------------
st.subheader("Build Schedule")
st.caption("Builds one shared plan for today across all of the owner's pets.")

if st.button("Generate schedule"):
    if not scheduler.get_tasks():
        st.warning("Add at least one task first.")
    else:
        st.session_state.plan = scheduler.build_plan()

plan = st.session_state.plan
if plan is not None:
    used, budget = plan.total_minutes(), plan.owner.available_minutes
    kcol1, kcol2, kcol3 = st.columns(3)
    kcol1.metric("Scheduled", len(plan.scheduled))
    kcol2.metric("Minutes used", f"{used} / {budget}")
    kcol3.metric("Skipped", len(plan.skipped))
    if budget:
        st.progress(min(used / budget, 1.0), text=f"{used / budget:.0%} of your time budget")

    if plan.scheduled:
        st.success(f"✅ Your plan for {plan.day:%A, %b %d} is ready.")

        # Sanity check with Scheduler.check_schedule: the plan should never
        # book two tasks at the same time.
        double_booked = scheduler.check_schedule(plan)
        if double_booked:
            for message in double_booked:
                st.error(message)
        else:
            st.caption("Checked: no two tasks in this plan overlap.")

        pet_names = sorted({item.pet.name for item in plan.scheduled})
        view = st.selectbox("Show", ["All pets"] + pet_names, key="plan_view")
        items = plan.scheduled if view == "All pets" else plan.for_pet(view)
        st.table([
            {
                "Time": f"{item.start_time:%H:%M}-{item.end_time:%H:%M}",
                "Pet": item.pet.name,
                "Task": item.task.title,
                "Priority": PRIORITY_LABEL[item.task.priority],
                "Why": item.reason,
            }
            for item in items
        ])
    else:
        st.warning("Nothing could be scheduled. Try adding more time or shorter tasks.")

    if plan.warnings:
        with st.expander(f"⚠️ {len(plan.warnings)} preferred-time clash(es) were resolved"):
            for warning in plan.warnings:
                st.warning(warning)

    if plan.skipped:
        st.warning(f"{len(plan.skipped)} task(s) didn't fit today:")
        st.table([
            {"Pet": item.pet.name, "Task": item.task.title,
             "Priority": PRIORITY_LABEL[item.task.priority], "Reason": item.reason}
            for item in plan.skipped
        ])

    with st.expander("Full explanation"):
        st.text(plan.explain())
