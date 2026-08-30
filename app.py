"""
Sebum / Oily-Skin Self-Assessment Survey
-----------------------------------------
A Streamlit form that collects demographic info + an 8-item oily-skin
questionnaire, tallies a points-based score, and appends each response
as a row in a CSV file.

Run locally:
    streamlit run app.py
"""

from __future__ import annotations

import csv
import os
from datetime import datetime, timezone

import gspread
import streamlit as st
from google.oauth2.service_account import Credentials

# --------------------------------------------------------------------------
# Configuration
# --------------------------------------------------------------------------

DATA_DIR = "data"
CSV_PATH = os.path.join(DATA_DIR, "responses.csv")

# Google Sheets is the primary store; the local CSV is only a fallback used
# if a submission can't reach the sheet (so no response is ever lost).
GOOGLE_SHEETS_SCOPES = ["https://www.googleapis.com/auth/spreadsheets"]

SEX_OPTIONS = ["Male", "Female"]

# Ethnicity options, grouped by broad category (Streamlit's selectbox has no
# native optgroup support, so the category is prefixed onto each label to
# keep the grouping visible in a single flat dropdown).
ETHNICITY_OPTIONS = [
    "Indo-Aryan — Punjabi",
    "Indo-Aryan — Gujarati",
    "Indo-Aryan — Marathi",
    "Indo-Aryan — Rajasthani / Marwari",
    "Indo-Aryan — Sindhi",
    "Indo-Aryan — Bihari",
    "Indo-Aryan — Bengali",
    "Indo-Aryan — Odia",
    "Indo-Aryan — Assamese",
    "Indo-Aryan — Kashmiri",
    "Indo-Aryan — Konkani",
    "Indo-Aryan — Himachali / Pahari",
    "Indo-Aryan — Haryanvi",
    "Indo-Aryan — Chhattisgarhi",
    "Dravidian — Tamil",
    "Dravidian — Telugu",
    "Dravidian — Kannada",
    "Dravidian — Malayali",
    "Dravidian — Tulu",
    "Dravidian — Gond",
    "Tibeto-Burman — Naga",
    "Tibeto-Burman — Mizo",
    "Tibeto-Burman — Bodo",
    "Tibeto-Burman — Manipuri (Meitei)",
    "Tibeto-Burman — Garo",
    "Tibeto-Burman — Bhutia / Sikkimese",
    "Tibeto-Burman — Arunachali (Nyishi, Adi, etc.)",
    "Tibeto-Burman — Tibetan (settled in India)",
    "Austroasiatic — Santhal",
    "Austroasiatic — Munda",
    "Austroasiatic — Ho",
    "Austroasiatic — Khasi",
    "Austroasiatic — Nicobarese",
    "Andamanese — Andamanese / Onge / Jarawa",
    "Other — Parsi",
    "Other — Anglo-Indian",
    "Other — Jewish (Bene Israel)",
    "Other / Not listed",
]

WEATHER_OPTIONS = [
    "Hot and humid",
    "Hot and dry",
    "Cold and humid",
    "Cold and dry",
    "Temperate and mild",
]

MUMBAI_DURATION_OPTIONS = [
    "Less than 1 year",
    "1–5 years",
    "5–10 years",
    "10+ years",
]

# Sentinel option that unlocks the free-text "specify ethnicity" field.
ETHNICITY_OTHER_VALUE = "Other / Not listed"

# The 8-item oily-skin questionnaire, parsed from questionnaire.txt.
# Each option is (label_shown_to_respondent, points_awarded).
QUESTIONS: list[dict] = [
    {
        "question": "1. How soon after washing your face does your skin appear shiny or oily?",
        "options": [
            ("Less than 1 hour", 4),
            ("1–2 hours", 3),
            ("3–4 hours", 2),
            ("5+ hours or never", 0),
        ],
    },
    {
        "question": "2. How frequently do you experience breakouts (pimples, blackheads, or whiteheads)?",
        "options": [
            ("Daily/Weekly", 4),
            ("Monthly", 3),
            ("Rarely", 2),
            ("Never", 0),
        ],
    },
    {
        "question": "3. Do you have a diagnosis of oily skin or seborrheic dermatitis from a dermatologist?",
        "options": [
            ("Yes, confirmed oily skin/seborrhea", 4),
            ("Suspect I have it", 3),
            ("Normal skin", 1),
            ("Dry skin", 0),
        ],
    },
    {
        "question": "4. How does humid or hot weather affect your skin?",
        "options": [
            ("Becomes extremely oily immediately", 3),
            ("Becomes somewhat oily", 2),
            ("No change", 1),
            ("Becomes dry", 0),
        ],
    },
    {
        "question": "5. How often do you feel the need to wash your face during the day (excluding your morning/night routine)?",
        "options": [
            ("More than twice a day", 4),
            ("Once a day", 3),
            ("Occasionally", 2),
            ("Never", 0),
        ],
    },
    {
        "question": "6. How frequently do your glasses slide down your nose or get oily smudges on the lenses?",
        "options": [
            ("Multiple times a day", 4),
            ("Once a day", 2),
            ("Rarely", 1),
            ("Never / I don't wear glasses", 0),
        ],
    },
    {
        "question": '7. How often do you experience "midday shine" specifically on your nose (the T-zone)?',
        "options": [
            ("Every single day", 4),
            ("Most days", 3),
            ("Only in hot weather", 2),
            ("Never", 0),
        ],
    },
    {
        "question": "8. How would you describe the texture of your skin right before you go to bed?",
        "options": [
            ("Very greasy/slick to the touch", 4),
            ("Slightly oily", 3),
            ("Normal/Smooth", 2),
            ("Rough or tight/dry", 0),
        ],
    },
]

# --------------------------------------------------------------------------
# Demographic point provisions
# --------------------------------------------------------------------------
# The demographic fields (sex, age, place of birth, ancestral hometown,
# ethnicity) do not currently carry points. To add scoring for any of them
# later, fill in the relevant dict below with {answer_value: points}. Age is
# numeric, so its map takes a function instead of a lookup dict.
#
# Example (uncomment / edit to activate):
#   SEX_POINTS = {"Male": 1, "Female": 0}
#   ETHNICITY_POINTS = {"Dravidian — Tamil": 2}
#   def AGE_POINTS(age: int) -> int:
#       return 1 if age < 25 else 0

SEX_POINTS: dict[str, int] = {}
ETHNICITY_POINTS: dict[str, int] = {}
PLACE_OF_BIRTH_POINTS: dict[str, int] = {}
MUMBAI_DURATION_POINTS: dict[str, int] = {}
ANCESTRAL_HOMETOWN_POINTS: dict[str, int] = {}
ANCESTRAL_HOMETOWN_WEATHER_POINTS: dict[str, int] = {}


def AGE_POINTS(age: int) -> int:  # noqa: N802 - kept upper-case for symmetry with the dicts above
    return 0


def demographic_score(
    sex: str,
    age: int,
    place_of_birth: str,
    mumbai_duration: str,
    ancestral_hometown: str,
    ancestral_hometown_weather: str,
    ethnicity: str,
) -> int:
    """Sums any points configured for the demographic fields (all 0 by default)."""
    return (
        SEX_POINTS.get(sex, 0)
        + AGE_POINTS(age)
        + PLACE_OF_BIRTH_POINTS.get(place_of_birth.strip(), 0)
        + MUMBAI_DURATION_POINTS.get(mumbai_duration, 0)
        + ANCESTRAL_HOMETOWN_POINTS.get(ancestral_hometown.strip(), 0)
        + ANCESTRAL_HOMETOWN_WEATHER_POINTS.get(ancestral_hometown_weather, 0)
        + ETHNICITY_POINTS.get(ethnicity, 0)
    )


# --------------------------------------------------------------------------
# CSV persistence
# --------------------------------------------------------------------------

def csv_fieldnames() -> list[str]:
    fields = [
        "timestamp_utc",
        "sex",
        "age",
        "place_of_birth",
        "mumbai_duration",
        "ancestral_hometown",
        "ancestral_hometown_weather",
        "ethnicity",
    ]
    for i in range(1, len(QUESTIONS) + 1):
        fields.append(f"q{i}_answer")
        fields.append(f"q{i}_points")
    fields.append("demographic_points")
    fields.append("total_score")
    return fields


@st.cache_resource(show_spinner=False)
def get_worksheet():
    """Authenticates with the service account and returns the target worksheet (cached per app lifetime)."""
    creds_info = dict(st.secrets["gcp_service_account"])
    credentials = Credentials.from_service_account_info(creds_info, scopes=GOOGLE_SHEETS_SCOPES)
    client = gspread.authorize(credentials)
    spreadsheet = client.open_by_key(st.secrets["spreadsheet_id"])
    return spreadsheet.sheet1


def _save_response_csv_backup(row: dict) -> None:
    os.makedirs(DATA_DIR, exist_ok=True)
    file_exists = os.path.isfile(CSV_PATH)
    with open(CSV_PATH, mode="a", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=csv_fieldnames())
        if not file_exists:
            writer.writeheader()
        writer.writerow(row)


def save_response(row: dict) -> tuple[str, str | None]:
    """Appends the response to the Google Sheet. Falls back to a local CSV
    backup (data/responses.csv) if the sheet can't be reached, so a
    submission is never silently lost.

    Returns (destination, error) where destination is "sheets" or
    "csv_backup", and error is the exception message when a fallback happened.
    """
    fieldnames = csv_fieldnames()
    values = [row.get(field, "") for field in fieldnames]
    try:
        worksheet = get_worksheet()
        existing = worksheet.get_all_values()
        has_header = any(any(str(cell).strip() for cell in r) for r in existing)
        if not has_header:
            worksheet.append_row(fieldnames)
        worksheet.append_row(values)
        return "sheets", None
    except Exception as exc:  # noqa: BLE001 - any failure should fall back, not crash the form
        _save_response_csv_backup(row)
        return "csv_backup", str(exc)


# --------------------------------------------------------------------------
# Streamlit UI
# --------------------------------------------------------------------------

st.set_page_config(page_title="Oily Skin (Sebum) Self-Assessment", page_icon="🧴", layout="centered")

st.title("🧴 Oily Skin (Sebum) Self-Assessment")
st.write(
    "Please fill in your details and answer every question honestly. "
    "Your responses are recorded anonymously for research purposes."
)

# The "About you" demographic fields live outside the form (rather than
# inside st.form) on purpose: the Ethnicity field below needs to reveal a
# free-text input the instant "Other / Not listed" is picked, and widgets
# inside a Streamlit form don't rerun the script until the form is
# submitted. Keeping these fields as normal top-level widgets lets that
# rerun happen immediately. Only the questionnaire + submit button need
# form batching, so they remain in st.form below.
st.subheader("About you")

col1, col2 = st.columns(2)
with col1:
    sex = st.radio("Sex", SEX_OPTIONS, index=None)
with col2:
    age = st.number_input("Age", min_value=0, max_value=120, value=None, step=1, placeholder="Enter your age")

place_of_birth = st.text_input("Place of birth")
mumbai_duration = st.selectbox(
    "How long have you been staying in Mumbai?",
    MUMBAI_DURATION_OPTIONS,
    index=None,
    placeholder="Select an option",
)
ancestral_hometown = st.text_input("Ancestral hometown")
ancestral_hometown_weather = st.selectbox(
    "How is the weather in your ancestral hometown?",
    WEATHER_OPTIONS,
    index=None,
    placeholder="Select an option",
)
ethnicity = st.selectbox(
    "Ethnicity",
    ETHNICITY_OPTIONS,
    index=None,
    placeholder="Select an ethnicity",
)
ethnicity_other = ""
if ethnicity == ETHNICITY_OTHER_VALUE:
    ethnicity_other = st.text_input(
        "Please specify your ethnicity :red[*]",
        help='Required because you selected "Other / Not listed".',
    )
    st.caption(
        ':red[*] This field is mandatory — you must enter your ethnicity '
        'before you can submit.'
    )

st.divider()

with st.form("sebum_survey_form"):
    st.subheader("Questionnaire")

    selected_answers: list[str | None] = []
    for i, q in enumerate(QUESTIONS, start=1):
        labels = [opt[0] for opt in q["options"]]
        answer = st.radio(q["question"], labels, index=None, key=f"q{i}")
        selected_answers.append(answer)
        st.write("")

    submitted = st.form_submit_button("SUBMIT", use_container_width=True)

if submitted:
    missing = []
    if not sex:
        missing.append("Sex")
    if age is None:
        missing.append("Age")
    if not place_of_birth.strip():
        missing.append("Place of birth")
    if not mumbai_duration:
        missing.append("How long have you been staying in Mumbai")
    if not ancestral_hometown.strip():
        missing.append("Ancestral hometown")
    if not ancestral_hometown_weather:
        missing.append("Ancestral hometown weather")
    if not ethnicity:
        missing.append("Ethnicity")
    if ethnicity == ETHNICITY_OTHER_VALUE and not ethnicity_other.strip():
        missing.append("Ethnicity (please specify)")
    for i, answer in enumerate(selected_answers, start=1):
        if answer is None:
            missing.append(f"Question {i}")

    if missing:
        st.error("Please complete the following before submitting: " + ", ".join(missing))
    else:
        # When the respondent typed a custom ethnicity, that free text *is*
        # the recorded ethnicity value (it replaces the "Other / Not
        # listed" placeholder) rather than living in a separate column, so
        # analysis/plotting works off a single ethnicity column.
        recorded_ethnicity = ethnicity_other.strip() if ethnicity == ETHNICITY_OTHER_VALUE else ethnicity

        row = {
            "timestamp_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "sex": sex,
            "age": int(age),
            "place_of_birth": place_of_birth.strip(),
            "mumbai_duration": mumbai_duration,
            "ancestral_hometown": ancestral_hometown.strip(),
            "ancestral_hometown_weather": ancestral_hometown_weather,
            "ethnicity": recorded_ethnicity,
        }

        question_points_total = 0
        for i, (q, answer) in enumerate(zip(QUESTIONS, selected_answers), start=1):
            points = dict(q["options"])[answer]
            row[f"q{i}_answer"] = answer
            row[f"q{i}_points"] = points
            question_points_total += points

        d_score = demographic_score(
            sex,
            int(age),
            place_of_birth,
            mumbai_duration,
            ancestral_hometown,
            ancestral_hometown_weather,
            recorded_ethnicity,
        )
        row["demographic_points"] = d_score
        row["total_score"] = question_points_total + d_score

        destination, error = save_response(row)

        if destination == "sheets":
            st.success(f"Thank you! Your response has been recorded. Total score: {row['total_score']}")
        else:
            st.warning(
                "Thank you! Your response was saved to a local backup file because the "
                f"Google Sheet could not be reached ({error}). Total score: {row['total_score']}"
            )
