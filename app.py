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
                ))
                st.session_state.plan = None
                st.success(f"Added '{title}' for {task_pet}.")
            except ValueError as err:
                st.error(str(err))

    all_tasks = scheduler.sort_by_priority(scheduler.get_tasks())
    if all_tasks:
        st.write("Current tasks:")
        st.table([
            {
                "Pet": pet.name,
                "Task": task.title,
                "Minutes": task.duration_minutes,
                "Priority": task.priority.name.lower(),
                "Status": "done" if task.completed else "pending",
            }
            for pet, task in all_tasks
        ])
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
    if plan.skipped:
        st.markdown("**Skipped**")
        st.table([
            {"Pet": item.pet.name, "Task": item.task.title, "Reason": item.reason}
            for item in plan.skipped
        ])
    with st.expander("Full explanation"):
        st.text(plan.explain())
