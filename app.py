from datetime import time

import streamlit as st

from pawpal_system import Owner, Pet, Priority, Scheduler, Task

st.set_page_config(page_title="PawPal+", page_icon="🐾", layout="centered")

st.title("🐾 PawPal+")

st.markdown(
    """
Welcome to the PawPal+ starter app.

This file is intentionally thin. It gives you a working Streamlit app so you can start quickly,
but **it does not implement the project logic**. Your job is to design the system and build it.

Use this app as your interactive demo once your backend classes/functions exist.
"""
)

with st.expander("Scenario", expanded=True):
    st.markdown(
        """
**PawPal+** is a pet care planning assistant. It helps a pet owner plan care tasks
for their pet(s) based on constraints like time, priority, and preferences.

You will design and implement the scheduling logic and connect it to this Streamlit UI.
"""
    )

with st.expander("What you need to build", expanded=True):
    st.markdown(
        """
At minimum, your system should:
- Represent pet care tasks (what needs to happen, how long it takes, priority)
- Represent the pet and the owner (basic info and preferences)
- Build a plan/schedule for a day that chooses and orders tasks based on constraints
- Explain the plan (why each task was chosen and when it happens)
"""
    )

st.divider()

PRIORITY_MAP = {"low": Priority.LOW, "medium": Priority.MEDIUM, "high": Priority.HIGH}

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

    # Warn about clashing preferred times as soon as tasks are entered.
    for warning in scheduler.conflict_warnings():
        st.warning(warning)

    if scheduler.get_tasks():
        st.write("Current tasks:")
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
            st.table([
                {
                    "Pet": pet.name,
                    "Task": task.title,
                    "Time": task.preferred_time.strftime("%H:%M") if task.preferred_time else "any",
                    "Minutes": task.duration_minutes,
                    "Priority": task.priority.name.lower(),
                    "Repeats": (f"{task.recurrence} x{task.frequency}"
                                if task.frequency > 1 else task.recurrence),
                    "Status": task.status_on(),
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
                    scheduler.mark_task_complete(*labels[choice])
                    st.session_state.plan = None
                    st.rerun()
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
    st.success(
        f"Scheduled {len(plan.scheduled)} task(s) using "
        f"{plan.total_minutes()} of {plan.owner.available_minutes} minutes."
    )
    if plan.scheduled:
        st.table([
            {
                "Time": f"{item.start_time:%H:%M}-{item.end_time:%H:%M}",
                "Pet": item.pet.name,
                "Task": item.task.title,
                "Why": item.reason,
            }
            for item in plan.scheduled
        ])
    for warning in plan.warnings:
        st.warning(warning)
    if plan.skipped:
        st.markdown("**Skipped**")
        st.table([
            {"Pet": item.pet.name, "Task": item.task.title, "Reason": item.reason}
            for item in plan.skipped
        ])
    with st.expander("Full explanation"):
        st.text(plan.explain())
