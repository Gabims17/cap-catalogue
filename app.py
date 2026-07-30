"""Football cap collection catalogue — local single-user Streamlit app.

Run:  streamlit run app.py

Two views:
  • Add Cap   — upload a cap photo, let Gemini draft the club profile, review /
                correct every field, then Save. Nothing is written until Save.
  • Dashboard — collection stats and geo breakdowns from caps JOIN clubs.
"""

from __future__ import annotations

import uuid
from pathlib import Path

import pandas as pd
import streamlit as st

import db
from gemini import GeminiError, recognise_cap

BASE_DIR = Path(__file__).resolve().parent
PHOTOS_DIR = BASE_DIR / "photos"

MIME_EXT = {
    "image/jpeg": ".jpg",
    "image/jpg": ".jpg",
    "image/png": ".png",
    "image/webp": ".webp",
}

st.set_page_config(page_title="Cap Collection", page_icon="🧢", layout="wide")

db.init_db()
PHOTOS_DIR.mkdir(exist_ok=True)


# --------------------------------------------------------------------------- #
# Helpers
# --------------------------------------------------------------------------- #

def parse_int(value) -> int | None:
    """Best-effort int from a form field; blank/garbage -> None."""
    if value is None:
        return None
    text = str(value).strip()
    if not text:
        return None
    try:
        return int(float(text))
    except ValueError:
        return None


def save_photo(uploaded_file) -> str:
    """Write an uploaded image under photos/ and return its relative path.

    Only the relative path is ever stored in the DB — never the image bytes.
    """
    ext = MIME_EXT.get(uploaded_file.type, Path(uploaded_file.name).suffix or ".jpg")
    filename = f"{uuid.uuid4().hex}{ext}"
    (PHOTOS_DIR / filename).write_bytes(uploaded_file.getvalue())
    # Forward-slash relative path so it reads the same on any OS.
    return f"photos/{filename}"


def empty_draft() -> dict:
    return {
        "name": "", "city": "", "region_state": "", "country": "",
        "continent": "", "founded_year": None, "stadium_name": "",
        "stadium_city": "", "fun_facts": "", "honours": [],
    }


# --------------------------------------------------------------------------- #
# Add Cap view
# --------------------------------------------------------------------------- #

def render_add_cap() -> None:
    st.header("➕ Add a cap")
    st.caption(
        "Upload the cap photo, optionally let AI draft the club details, then "
        "review and correct everything before saving. AI guesses are often wrong "
        "— especially title counts and founding years."
    )

    cap_file = st.file_uploader(
        "Cap photo", type=["jpg", "jpeg", "png", "webp"], key="cap_uploader"
    )

    col_img, col_actions = st.columns([1, 2])
    with col_img:
        if cap_file is not None:
            st.image(cap_file.getvalue(), caption="Cap to catalogue", width=260)

    with col_actions:
        if cap_file is not None:
            if st.button("🔍 Identify with AI", type="primary"):
                with st.spinner("Asking Gemini to identify the club…"):
                    try:
                        st.session_state.draft = recognise_cap(
                            cap_file.getvalue(), cap_file.type or "image/jpeg"
                        )
                        st.success("Draft ready — review and correct below.")
                    except GeminiError as exc:
                        st.error(str(exc))
        else:
            st.info("Upload a cap photo to begin.")
            st.session_state.pop("draft", None)

    if cap_file is None:
        return

    draft = st.session_state.get("draft", empty_draft())
    _render_review_form(cap_file, draft)


def _render_review_form(cap_file, draft: dict) -> None:
    st.divider()
    st.subheader("Review & correct")

    with st.form("cap_form", clear_on_submit=False):
        st.markdown("**Club**")
        c1, c2, c3 = st.columns(3)
        name = c1.text_input("Club name *", value=draft.get("name", ""))
        city = c2.text_input("City", value=draft.get("city", ""))
        region_state = c3.text_input("Region / state", value=draft.get("region_state", ""))

        c4, c5, c6 = st.columns(3)
        country = c4.text_input("Country", value=draft.get("country", ""))
        continent = c5.text_input("Continent", value=draft.get("continent", ""))
        founded_year = c6.text_input(
            "Founded year",
            value="" if draft.get("founded_year") is None else str(draft["founded_year"]),
        )

        c7, c8 = st.columns(2)
        stadium_name = c7.text_input("Stadium name", value=draft.get("stadium_name", ""))
        stadium_city = c8.text_input("Stadium city", value=draft.get("stadium_city", ""))

        fun_facts = st.text_area("Fun facts", value=draft.get("fun_facts", ""), height=80)

        st.markdown("**Honours**  — tick *Major* for the club's principal titles.")
        honours_df = pd.DataFrame(
            draft.get("honours") or [],
            columns=["competition", "titles_count", "most_recent_year", "is_major"],
        )
        edited_honours = st.data_editor(
            honours_df,
            num_rows="dynamic",
            use_container_width=True,
            key="honours_editor",
            column_config={
                "competition": st.column_config.TextColumn("Competition"),
                "titles_count": st.column_config.NumberColumn("Titles", min_value=0, step=1),
                "most_recent_year": st.column_config.NumberColumn(
                    "Most recent", min_value=1800, max_value=2100, step=1
                ),
                "is_major": st.column_config.CheckboxColumn("Major"),
            },
        )

        st.markdown("**This cap**")
        c9, c10 = st.columns(2)
        acquired_date = c9.date_input("Acquired date", value=None, format="YYYY-MM-DD")
        notes = c10.text_input("Notes", value="")
        stadium_file = st.file_uploader(
            "Stadium photo (optional)",
            type=["jpg", "jpeg", "png", "webp"],
            key="stadium_uploader",
        )

        submitted = st.form_submit_button("💾 Save cap", type="primary")

    if not submitted:
        return

    if not name.strip():
        st.error("Club name is required.")
        return

    club = {
        "name": name,
        "city": city,
        "region_state": region_state,
        "country": country,
        "continent": continent,
        "founded_year": parse_int(founded_year),
        "stadium_name": stadium_name,
        "stadium_city": stadium_city,
        "fun_facts": fun_facts,
    }

    honours = []
    for _, row in edited_honours.iterrows():
        competition = str(row.get("competition") or "").strip()
        if not competition:
            continue
        honours.append(
            {
                "competition": competition,
                "titles_count": parse_int(row.get("titles_count")),
                "most_recent_year": parse_int(row.get("most_recent_year")),
                "is_major": bool(row.get("is_major")),
            }
        )

    try:
        cap_photo_path = save_photo(cap_file)
        stadium_photo_path = save_photo(stadium_file) if stadium_file else None
        cap = {
            "cap_photo_path": cap_photo_path,
            "stadium_photo_path": stadium_photo_path,
            "acquired_date": acquired_date.isoformat() if acquired_date else None,
            "notes": notes,
        }
        db.save_cap_entry(club, honours, cap)
    except Exception as exc:  # keep the UI alive on any write error
        st.error(f"Could not save: {exc}")
        return

    st.session_state.pop("draft", None)
    st.success(f"Saved cap for {name.strip()}. 🧢")
    st.balloons()


# --------------------------------------------------------------------------- #
# Dashboard view
# --------------------------------------------------------------------------- #

def _bar(rows, x_label: str) -> None:
    df = pd.DataFrame([dict(r) for r in rows])
    if df.empty:
        st.info("No data yet.")
        return
    st.bar_chart(df.set_index("label")["caps"], y_label="Caps", x_label=x_label)
    st.dataframe(
        df.rename(columns={"label": x_label, "caps": "Caps"}),
        use_container_width=True,
        hide_index=True,
    )


def render_dashboard() -> None:
    st.header("📊 Collection dashboard")

    with db.connect() as conn:
        total = db.total_caps(conn)
        if total == 0:
            st.info("No caps saved yet. Add one in the **Add Cap** tab.")
            return

        clubs = db.distinct_clubs(conn)
        oldest = db.oldest_club(conn)
        major_titles = db.total_major_titles(conn)
        by_continent = db.caps_by(conn, "continent")
        by_country = db.caps_by(conn, "country")
        by_region = db.caps_by(conn, "region_state")
        per_club = db.caps_per_club(conn)
        top = db.top_countries(conn, limit=5)

    m1, m2, m3, m4 = st.columns(4)
    m1.metric("Total caps", total)
    m2.metric("Distinct clubs", clubs)
    m3.metric("Major titles (collection)", major_titles)
    if oldest:
        m4.metric("Oldest club", oldest["name"], f"est. {oldest['founded_year']}")
    else:
        m4.metric("Oldest club", "—")

    st.divider()
    st.subheader("Where your caps come from")
    t_cont, t_country, t_region = st.tabs(["By continent", "By country", "By region / state"])
    with t_cont:
        _bar(by_continent, "Continent")
    with t_country:
        _bar(by_country, "Country")
    with t_region:
        _bar(by_region, "Region / state")

    st.divider()
    c_left, c_right = st.columns(2)
    with c_left:
        st.subheader("Collection depth (caps per club)")
        _bar(per_club, "Club")
    with c_right:
        st.subheader("Top countries")
        top_df = pd.DataFrame([dict(r) for r in top])
        if top_df.empty:
            st.info("No data yet.")
        else:
            st.dataframe(
                top_df.rename(columns={"label": "Country", "caps": "Caps"}),
                use_container_width=True,
                hide_index=True,
            )


# --------------------------------------------------------------------------- #
# Main
# --------------------------------------------------------------------------- #

st.title("🧢 Football Cap Collection")
add_tab, dash_tab = st.tabs(["Add Cap", "Dashboard"])
with add_tab:
    render_add_cap()
with dash_tab:
    render_dashboard()
