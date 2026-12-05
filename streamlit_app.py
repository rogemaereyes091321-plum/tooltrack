"""Streamlit entry point for the ToolTrack workshop inventory system."""

from __future__ import annotations

import copy
import os
import random
import secrets
from datetime import date
from pathlib import Path

import streamlit as st
from streamlit.errors import StreamlitSecretNotFoundError
from supabase import create_client

import app as core


DATABASE_TABLE = "tooltrack_state"
PHOTO_BUCKET = "tooltrack-photos"
MAX_PHOTO_BYTES = 1_000_000


class SupabaseDataStore:
    def __init__(self, client):
        self.client = client

    def load(self):
        result = (
            self.client.table(DATABASE_TABLE)
            .select("payload")
            .eq("id", "main")
            .limit(1)
            .execute()
        )
        if result.data:
            return result.data[0]["payload"]
        return self._seed()

    def _seed(self):
        email = st.secrets.get("bootstrap_admin", {}).get("email", "").strip().lower()
        password = st.secrets.get("bootstrap_admin", {}).get("password", "")
        if not email or len(password) < 12:
            raise RuntimeError(
                "The Supabase database is empty. Add bootstrap_admin.email and "
                "bootstrap_admin.password (at least 12 characters) to Streamlit "
                "secrets before the first launch."
            )

        data = copy.deepcopy(core.DATA)
        admin = next(
            (account for account in data["accounts"] if account.get("id") == "admin"),
            {**core.USERS[0]},
        )
        salt = secrets.token_bytes(16)
        admin.update(
            {
                "name": "Workshop Admin",
                "role": "admin",
                "email": email,
                "phone": "",
                "salt": salt.hex(),
                "password_hash": core.password_hash(password, salt),
            }
        )
        # Published deployments must not retain the demo accounts/passwords.
        data["accounts"] = [admin]
        self.client.table(DATABASE_TABLE).insert(
            {"id": "main", "payload": data}
        ).execute()
        return data

    def save(self, data):
        self.client.table(DATABASE_TABLE).upsert(
            {"id": "main", "payload": copy.deepcopy(data)}
        ).execute()

    def upload_photo(self, uploaded_file):
        content = uploaded_file.getvalue()
        if not content or len(content) > MAX_PHOTO_BYTES:
            raise ValueError("Choose an image smaller than 1 MB.")
        content_type = uploaded_file.type
        extensions = {
            "image/jpeg": "jpg",
            "image/png": "png",
            "image/webp": "webp",
        }
        extension = extensions.get(content_type)
        if not extension:
            raise ValueError("Upload a JPG, PNG, or WebP image.")

        path = f"tool-{secrets.token_hex(12)}.{extension}"
        self.client.storage.from_(PHOTO_BUCKET).upload(
            path,
            content,
            file_options={"content-type": content_type, "upsert": "true"},
        )
        return self.client.storage.from_(PHOTO_BUCKET).get_public_url(path)


class LocalDataStore:
    def load(self):
        return core.DATA

    def upload_photo(self, uploaded_file):
        content = uploaded_file.getvalue()
        if not content or len(content) > MAX_PHOTO_BYTES:
            raise ValueError("Choose an image smaller than 1 MB.")

        extensions = {
            "image/jpeg": (b"\xff\xd8\xff", ".jpg"),
            "image/png": (b"\x89PNG\r\n\x1a\n", ".png"),
            "image/webp": (b"RIFF", ".webp"),
        }
        image_type = extensions.get(uploaded_file.type)
        if not image_type:
            raise ValueError("Upload a JPG, PNG, or WebP image.")
        signature, extension = image_type
        if not content.startswith(signature) or (
            uploaded_file.type == "image/webp" and content[8:12] != b"WEBP"
        ):
            raise ValueError("The uploaded file does not match its image format.")

        core.IMAGE_DIR.mkdir(parents=True, exist_ok=True)
        target = core.IMAGE_DIR / f"tool-{secrets.token_hex(12)}{extension}"
        temporary = target.with_suffix(target.suffix + ".tmp")
        temporary.write_bytes(content)
        temporary.replace(target)
        return f"/images/{target.name}"


def is_streamlit_cloud():
    return (
        os.environ.get("USER") == "appuser"
        or os.environ.get("HOME") == "/home/appuser"
        or "STREAMLIT_SERVER_RUN_ON_SAVE" in os.environ
    )


def show_photo(store, photo_url, **kwargs):
    if isinstance(store, LocalDataStore) and photo_url.startswith("/images/"):
        photo_url = core.IMAGE_DIR / Path(photo_url).name
    st.image(photo_url, **kwargs)


@st.cache_resource
def get_store():
    try:
        database_secrets = st.secrets.get("supabase", {})
    except StreamlitSecretNotFoundError:
        database_secrets = {}
    url_value = database_secrets.get("url", "")
    service_key_value = database_secrets.get("service_role_key", "")
    url = url_value.strip() if isinstance(url_value, str) else ""
    service_key = (
        service_key_value.strip() if isinstance(service_key_value, str) else ""
    )
    if not url and not service_key and not is_streamlit_cloud():
        core.DATA_STORE = None
        return LocalDataStore()
    if not url or not service_key:
        missing = []
        if not url:
            missing.append("supabase.url")
        if not service_key:
            missing.append("supabase.service_role_key")
        raise RuntimeError(
            f"Missing required Streamlit secret(s): {', '.join(missing)}. "
            "In Streamlit Community Cloud, add the settings under app Settings "
            "> Secrets. For local Supabase use, copy "
            ".streamlit/secrets.toml.example to .streamlit/secrets.toml. "
            "See README.md."
        )
    store = SupabaseDataStore(create_client(url, service_key))
    core.configure_data_store(store)
    return store


def refresh_data(store):
    with core.LOCK:
        core.DATA = store.load()


def perform_action(store, action, body, user_id):
    with core.LOCK:
        core.DATA = store.load()
        body["user_id"] = user_id
        return action(body)


def active_loans():
    return [loan for loan in core.DATA["loans"] if not loan["returned"]]


def is_overdue(loan):
    return not loan["returned"] and loan["due"] < date.today().isoformat()


def visible_loans(user):
    loans = active_loans()
    if user["role"] != "admin":
        loans = [loan for loan in loans if loan["borrower_id"] == user["id"]]
    return loans


def flash_result(result):
    st.success(result.get("message", "Saved."))


def login_page(store):
    st.title("🔧 ToolTrack")
    st.caption("Workshop inventory and lending")
    mode = st.radio("Account", ["Sign in", "Create account"], horizontal=True)
    if mode == "Sign in":
        with st.form("login"):
            identifier = st.text_input("Email or phone")
            password = st.text_input("Password", type="password")
            submitted = st.form_submit_button("Sign in", type="primary")
        if submitted:
            with core.LOCK:
                core.DATA = store.load()
                result = core.authenticate(identifier, password)
            if result:
                st.session_state["tooltrack_user_id"] = result["user"]["id"]
                st.rerun()
            st.error("Invalid email/phone or password.")
    else:
        with st.form("register"):
            name = st.text_input("Full name", max_chars=80)
            email = st.text_input("Email")
            phone = st.text_input("Phone (optional)")
            password = st.text_input("Password", type="password")
            confirmation = st.text_input("Confirm password", type="password")
            submitted = st.form_submit_button("Create borrower account", type="primary")
        if submitted:
            try:
                result = perform_action(
                    store,
                    core.register_account,
                    {
                        "name": name,
                        "email": email,
                        "phone": phone,
                        "password": password,
                        "password_confirmation": confirmation,
                    },
                    "",
                )
            except (ValueError, OSError) as exc:
                st.error(str(exc))
            else:
                st.session_state["tooltrack_user_id"] = result["user"]["id"]
                st.success("Account created.")
                st.rerun()


def dashboard_page(user):
    state = core.api_state(user["id"])
    loans = visible_loans(user)
    overdue_count = sum(is_overdue(loan) for loan in active_loans())
    columns = st.columns(4)
    for column, label, value in zip(
        columns,
        ("Tools", "Checked out to you" if user["role"] != "admin" else "Checked out", "Overdue", "Needs repair"),
        (state["stats"]["total"], len(loans), overdue_count, state["stats"]["repair"]),
    ):
        column.metric(label, value)

    st.subheader("Inventory by category")
    category_counts = {}
    for tool in core.DATA["tools"]:
        category_counts[tool["category"]] = category_counts.get(tool["category"], 0) + 1
    if category_counts:
        st.bar_chart(category_counts)

    st.subheader("Active loans")
    if loans:
        st.dataframe(
            [
                {
                    "Tool": loan["tool_id"],
                    "Borrower": loan["borrower"],
                    "Due": loan["due"],
                    "Status": "Overdue" if is_overdue(loan) else "On loan",
                }
                for loan in loans
            ],
            use_container_width=True,
            hide_index=True,
        )
    else:
        st.info("There are no active loans for this account.")


def inventory_page(store, user):
    st.title("Tools & equipment")
    tools = core.DATA["tools"]
    categories = ["All"] + sorted({tool["category"] for tool in tools})
    filters = st.columns([2, 1, 1])
    query = filters[0].text_input("Search name, ID, category, or location")
    category = filters[1].selectbox("Category", categories)
    status = filters[2].selectbox(
        "Status", ["All", "Available", "Borrowed", "Overdue", "Repair"]
    )
    query = query.casefold().strip()
    filtered = []
    for tool in tools:
        loan = next((item for item in active_loans() if item["tool_id"] == tool["id"]), None)
        tool_status = "Overdue" if loan and is_overdue(loan) else tool["status"]
        haystack = " ".join(
            (tool["name"], tool["id"], tool["category"], tool["location"])
        ).casefold()
        if query and query not in haystack:
            continue
        if category != "All" and tool["category"] != category:
            continue
        if status != "All" and tool_status != status:
            continue
        filtered.append((tool, loan))

    if user["role"] == "admin":
        with st.expander("Add tool"):
            with st.form("add_tool", clear_on_submit=True):
                columns = st.columns(2)
                tool_id = columns[0].text_input("Tool ID", max_chars=32)
                name = columns[1].text_input("Name", max_chars=80)
                category_options = list(core.PHOTO_URLS)
                new_category = st.selectbox("Category", category_options)
                condition = st.selectbox(
                    "Condition", ["Good", "Fair", "Needs repair", "Damaged"]
                )
                location = st.text_input("Storage location", max_chars=80)
                photo = st.file_uploader(
                    "Photo (JPG, PNG, or WebP; up to 1 MB)",
                    type=["jpg", "jpeg", "png", "webp"],
                )
                photo_url = st.text_input("Or HTTPS photo URL (optional)")
                submitted = st.form_submit_button("Add tool", type="primary")
            if submitted:
                try:
                    image_url = store.upload_photo(photo) if photo else photo_url
                    result = perform_action(
                        store,
                        core.add_tool,
                        {
                            "id": tool_id,
                            "name": name,
                            "category": new_category,
                            "condition": condition,
                            "location": location,
                            "photo_url": image_url,
                        },
                        user["id"],
                    )
                except (ValueError, OSError, PermissionError) as exc:
                    st.error(str(exc))
                else:
                    flash_result(result)
                    st.rerun()

    if not filtered:
        st.info("No tools match those filters.")
    for start in range(0, len(filtered), 3):
        columns = st.columns(3)
        for column, (tool, loan) in zip(columns, filtered[start : start + 3]):
            with column:
                with st.container(border=True):
                    if tool.get("photo_url"):
                        show_photo(store, tool["photo_url"], use_container_width=True)
                    else:
                        st.markdown(f"### {core.TOOL_PICTURES.get(tool['name'].lower(), '🔧')}")
                    st.markdown(f"**{tool['name']}** · `{tool['id']}`")
                    st.caption(
                        f"{tool['category']} · {tool['condition']} · {tool['location']}"
                    )
                    st.progress(max(0, min(100, int(tool["health"]))) / 100)
                    st.caption(f"Health {tool['health']}% · {tool['usage_count']} uses")
                    if tool["status"] == "Available":
                        if st.button("Borrow", key=f"borrow_{tool['id']}"):
                            st.session_state["borrow_tool_id"] = tool["id"]
                            st.session_state["tooltrack_page"] = "Borrow / Return"
                            st.rerun()
                    elif loan and (user["role"] == "admin" or loan["borrower_id"] == user["id"]):
                        if st.button("Return", key=f"return_{tool['id']}"):
                            try:
                                result = perform_action(
                                    store, core.return_tool, {"tool_id": tool["id"]}, user["id"]
                                )
                            except (ValueError, PermissionError, OSError) as exc:
                                st.error(str(exc))
                            else:
                                flash_result(result)
                                st.rerun()
                    else:
                        st.caption(tool["status"])
                    if user["role"] == "admin":
                        with st.expander("Admin actions"):
                            with st.form(f"photo_{tool['id']}"):
                                image = st.file_uploader(
                                    "Replace photo",
                                    type=["jpg", "jpeg", "png", "webp"],
                                    key=f"upload_{tool['id']}",
                                )
                                photo_link = st.text_input(
                                    "Or HTTPS URL", key=f"url_{tool['id']}"
                                )
                                photo_submit = st.form_submit_button("Save photo")
                            if photo_submit:
                                try:
                                    updated_url = store.upload_photo(image) if image else photo_link
                                    result = perform_action(
                                        store,
                                        core.update_tool_photo,
                                        {
                                            "tool_id": tool["id"],
                                            "photo_url": updated_url,
                                        },
                                        user["id"],
                                    )
                                except (ValueError, OSError, PermissionError) as exc:
                                    st.error(str(exc))
                                else:
                                    flash_result(result)
                                    st.rerun()
                            with st.form(f"damage_{tool['id']}"):
                                note = st.text_input("Damage / repair note")
                                damage_submit = st.form_submit_button("Report damage")
                            if damage_submit:
                                try:
                                    result = perform_action(
                                        store,
                                        core.report_damage,
                                        {"tool_id": tool["id"], "note": note},
                                        user["id"],
                                    )
                                except (ValueError, PermissionError, OSError) as exc:
                                    st.error(str(exc))
                                else:
                                    flash_result(result)
                                    st.rerun()


def borrow_page(store, user):
    st.title("Borrow / Return")
    borrow_tab, return_tab = st.tabs(["Borrow", "Return"])
    available = [tool for tool in core.DATA["tools"] if tool["status"] == "Available"]
    with borrow_tab:
        if not available:
            st.info("No tools are available to borrow right now.")
        else:
            default_id = st.session_state.pop("borrow_tool_id", "")
            tool_ids = [tool["id"] for tool in available]
            default_index = tool_ids.index(default_id) if default_id in tool_ids else 0
            with st.form("borrow_form"):
                selected_id = st.selectbox(
                    "Tool",
                    tool_ids,
                    index=default_index,
                    format_func=lambda value: next(
                        f"{tool['name']} · {tool['id']}"
                        for tool in available
                        if tool["id"] == value
                    ),
                )
                if user["role"] == "admin":
                    borrowers = [
                        account for account in core.DATA["accounts"]
                        if account["role"] == "borrower"
                    ]
                    if borrowers:
                        borrower_id = st.selectbox(
                            "Borrower",
                            [account["id"] for account in borrowers],
                            format_func=lambda value: next(
                                account["name"] for account in borrowers if account["id"] == value
                            ),
                        )
                    else:
                        borrower_id = None
                        st.warning("No borrower accounts exist yet. Ask the borrower to register.")
                else:
                    borrower_id = user["id"]
                    st.text_input("Borrower", value=user["name"], disabled=True)
                due = st.date_input("Due date", min_value=date.today(), value=date.today())
                note = st.text_input("Project / note", max_chars=180)
                submitted = st.form_submit_button("Confirm checkout", type="primary")
            if submitted:
                if not borrower_id:
                    st.error("A borrower account is required.")
                else:
                    try:
                        result = perform_action(
                            store,
                            core.borrow_tool,
                            {
                                "tool_id": selected_id,
                                "borrower_id": borrower_id,
                                "due": due.isoformat(),
                                "note": note,
                            },
                            user["id"],
                        )
                    except (ValueError, PermissionError, OSError) as exc:
                        st.error(str(exc))
                    else:
                        flash_result(result)
                        st.rerun()
    with return_tab:
        loans = visible_loans(user)
        if not loans:
            st.info("No active checkouts to return.")
        for loan in loans:
            tool = next(
                (item for item in core.DATA["tools"] if item["id"] == loan["tool_id"]),
                None,
            )
            columns = st.columns([3, 2, 2, 1])
            columns[0].write(f"**{tool['name'] if tool else loan['tool_id']}**")
            columns[1].write(loan["borrower"])
            columns[2].write(f"Due {loan['due']}" + (" · OVERDUE" if is_overdue(loan) else ""))
            if columns[3].button("Return", key=f"loan_return_{loan['id']}"):
                try:
                    result = perform_action(
                        store, core.return_tool, {"tool_id": loan["tool_id"]}, user["id"]
                    )
                except (ValueError, PermissionError, OSError) as exc:
                    st.error(str(exc))
                else:
                    flash_result(result)
                    st.rerun()


def history_page(user):
    rows = list(reversed(core.DATA["history"]))
    if user["role"] != "admin":
        rows = [row for row in rows if row["borrower"] == user["name"]]
    st.title("Activity history")
    st.dataframe(
        [
            {
                "Tool": row["tool_name"],
                "Tool ID": row["tool_id"],
                "Borrower": row["borrower"],
                "Activity": row["action"],
                "Date": row["date"],
                "Due": row["due"],
            }
            for row in rows
        ],
        use_container_width=True,
        hide_index=True,
    )


def maintenance_page(store, user):
    st.title("Maintenance")
    tasks = sorted(core.DATA["maintenance"], key=lambda item: item["due"])
    for task in tasks:
        columns = st.columns([2, 3, 2, 1])
        columns[0].write(f"**{task['tool_name']}**")
        columns[1].write(task["task"])
        columns[2].write(f"{task['status']} · {task['due']}")
        if (
            user["role"] == "admin"
            and task["status"] != "Complete"
            and columns[3].button("Complete", key=f"complete_{task['id']}")
        ):
            try:
                result = perform_action(
                    store, core.complete_maintenance, {"id": task["id"]}, user["id"]
                )
            except (ValueError, PermissionError, OSError) as exc:
                st.error(str(exc))
            else:
                flash_result(result)
                st.rerun()


def reports_page(user):
    st.title("Reports & insights")
    counts = {
        "Checkouts": sum(row["action"] == "Borrowed" for row in core.DATA["history"]),
        "Returns": sum(row["action"] == "Returned" for row in core.DATA["history"]),
        "Overdue now": sum(is_overdue(loan) for loan in active_loans()),
        "Repair queue": sum(tool["status"] == "Repair" for tool in core.DATA["tools"]),
    }
    columns = st.columns(len(counts))
    for column, (label, value) in zip(columns, counts.items()):
        column.metric(label, value)
    st.download_button(
        "Download CSV",
        data=core.csv_report(),
        file_name="tooltrack-report.csv",
        mime="text/csv",
    )
    st.download_button(
        "Download PDF",
        data=core.pdf_report(),
        file_name="tooltrack-report.pdf",
        mime="application/pdf",
    )


def quiz_page(store):
    st.title("Tool ID challenge")
    tools = core.DATA["tools"]
    if len(tools) < 4:
        st.info("Add at least four tools to play the quiz.")
        return
    if st.button("Start / restart quiz", type="primary"):
        questions = random.sample(tools, min(10, len(tools)))
        st.session_state["tooltrack_quiz"] = [
            {
                "tool": tool,
                "choices": random.sample(
                    [tool] + random.sample(
                        [item for item in tools if item["id"] != tool["id"]],
                        min(3, len(tools) - 1),
                    ),
                    min(4, len(tools)),
                ),
            }
            for tool in questions
        ]
        st.session_state["tooltrack_quiz_index"] = 0
        st.session_state["tooltrack_quiz_score"] = 0
        st.rerun()

    questions = st.session_state.get("tooltrack_quiz")
    if not questions:
        st.write("Identify workshop tools and get a safety tip after each answer.")
        return
    index = st.session_state["tooltrack_quiz_index"]
    if index >= len(questions):
        st.metric("Score", f"{st.session_state['tooltrack_quiz_score']} / {len(questions) * 10}")
        st.success("Challenge complete.")
        return

    question = questions[index]
    tool = question["tool"]
    st.progress(index / len(questions), text=f"Question {index + 1} of {len(questions)}")
    if tool.get("photo_url"):
        show_photo(store, tool["photo_url"], width=360)
    else:
        st.markdown(f"# {core.TOOL_PICTURES.get(tool['name'].lower(), '🔧')}")
    if "selected" not in question:
        choice_ids = [choice["id"] for choice in question["choices"]]
        with st.form(f"quiz_answer_{index}"):
            selected = st.radio(
                "Which tool is shown?",
                choice_ids,
                format_func=lambda value: next(
                    choice["name"] for choice in question["choices"] if choice["id"] == value
                ),
            )
            submitted = st.form_submit_button("Answer")
        if submitted:
            question["selected"] = selected
            question["correct"] = selected == tool["id"]
            if question["correct"]:
                st.session_state["tooltrack_quiz_score"] += 10
            st.rerun()

    if "selected" in question:
        lesson_key = next(
            (
                key for key in sorted(core.TOOL_LESSONS, key=len, reverse=True)
                if key in tool["name"].lower()
            ),
            None,
        )
        if question["correct"]:
            st.success("Correct!")
        else:
            st.info(f"The correct answer is {tool['name']}.")
        if lesson_key:
            use, tip = core.TOOL_LESSONS[lesson_key]
            st.write(f"**What it's for:** {use}")
            st.write(f"**Safety tip:** {tip}")
        if st.button("Next question", key=f"next_quiz_{index}"):
            st.session_state["tooltrack_quiz_index"] += 1
            st.rerun()


def main():
    st.set_page_config(page_title="ToolTrack", page_icon="🔧", layout="wide")
    try:
        store = get_store()
    except RuntimeError as exc:
        st.error(str(exc))
        st.stop()
    refresh_data(store)
    if isinstance(store, LocalDataStore):
        st.warning(
            "Running locally without Supabase. Data is saved to "
            "tooltrack_data.json and is not suitable for deployment."
        )

    user_id = st.session_state.get("tooltrack_user_id")
    user = core.person(user_id) if user_id else None
    if not user:
        login_page(store)
        return

    with st.sidebar:
        st.title("🔧 ToolTrack")
        st.caption(f"{user['name']} · {user['role'].title()}")
        page = st.radio(
            "Navigation",
            [
                "Dashboard",
                "Tools & equipment",
                "Tool quiz",
                "Borrow / Return",
                "History",
                "Maintenance",
                "Reports",
                "About / Help",
            ],
            key="tooltrack_page",
        )
        if st.button("Sign out"):
            st.session_state.pop("tooltrack_user_id", None)
            st.rerun()

    if page == "Dashboard":
        dashboard_page(user)
    elif page == "Tools & equipment":
        inventory_page(store, user)
    elif page == "Tool quiz":
        quiz_page(store)
    elif page == "Borrow / Return":
        borrow_page(store, user)
    elif page == "History":
        history_page(user)
    elif page == "Maintenance":
        maintenance_page(store, user)
    elif page == "Reports":
        reports_page(user)
    else:
        st.title("About & help")
        st.write(
            "Use the inventory to search and manage workshop equipment, check tools "
            "out and back in, track maintenance, play the tool quiz, and export reports."
        )
        st.info(
            "Data and uploaded photos are stored in Supabase. Create a borrower "
            "account from the sign-in screen; the administrator account is set "
            "using Streamlit secrets during the first database setup."
        )


if __name__ == "__main__":
    main()
