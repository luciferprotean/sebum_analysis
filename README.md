# Oily Skin (Sebum) Self-Assessment Survey

A small Streamlit form for a sebum/oily-skin research project. It collects a
few demographic fields plus an 8-item questionnaire (parsed from
`questionnaire.txt`), tallies a points-based score per submission, and
appends each response as a row to a **Google Sheet**.

## Structure

```
.
├── app.py                 # the Streamlit app
├── questionnaire.txt      # original source questionnaire (points reference)
├── requirements.txt       # Python dependencies
├── data/
│   └── .gitkeep           # local CSV fallback lives here (git-ignored) if the Sheet is unreachable
├── .streamlit/
│   └── secrets.toml       # Google service-account creds + spreadsheet ID — NEVER commit this
├── .gitignore
└── README.md
```

## Storage: Google Sheets (primary) + local CSV (fallback)

Every submission is appended as a row to the configured Google Sheet. If the
Sheet can't be reached (network issue, revoked permissions, etc.), the
response is instead appended to `data/responses.csv` so nothing is lost —
the UI tells the respondent which path was used. `data/responses.csv` itself
is git-ignored since it may contain respondent data.

## One-time Google Cloud setup (already done for this project)

1. A Google Cloud service account (`bhumitara@sebumresearch.iam.gserviceaccount.com`) was created with a JSON key.
2. The target Google Sheet was shared with that service account email as **Editor**.
3. The service-account JSON was converted into `.streamlit/secrets.toml`:
   ```toml
   spreadsheet_id = "11UuuBv3KKdQGa5XOjRhUm6cxejRnk-5Z1x144SaLgbE"

   [gcp_service_account]
   type = "service_account"
   project_id = "..."
   private_key = "..."
   client_email = "..."
   # ...etc, straight from the downloaded JSON key
   ```

If you ever need to rotate the key or point at a different sheet, regenerate
`.streamlit/secrets.toml` the same way and re-share the new sheet with the
service account's `client_email`.

## Running locally

```bash
pip install -r requirements.txt
streamlit run app.py
```

`.streamlit/secrets.toml` must exist locally (see above) for the app to
reach the Sheet — Streamlit loads it automatically.

## Deploying to Streamlit Community Cloud

1. Push this folder to a GitHub repo. **`.streamlit/secrets.toml` and the raw service-account `.json` key are git-ignored on purpose — they will NOT be pushed.**
2. On [share.streamlit.io](https://share.streamlit.io), create a new app pointing at this repo, branch, and `app.py` as the main file.
3. In the app's **Settings → Secrets**, paste the *entire contents* of your local `.streamlit/secrets.toml` file (same TOML format — `spreadsheet_id` plus the `[gcp_service_account]` table). This is how the deployed app gets the credentials without them ever touching git.
4. Deploy.

## Scoring

Each questionnaire answer carries points (see `QUESTIONS` in `app.py`,
sourced from `questionnaire.txt`). The demographic fields — sex, age, place
of birth, ancestral hometown, ethnicity — currently carry **no** points, but
the scoring function (`demographic_score` in `app.py`) already sums them in,
reading from per-field point maps (`SEX_POINTS`, `ETHNICITY_POINTS`, etc.)
that are empty by default. To assign points to a demographic field later,
just fill in its dict (or the `AGE_POINTS` function) — no other code changes
needed.

## Ethnicity list

The ethnicity dropdown groups options by broad category (Indo-Aryan,
Dravidian, Tibeto-Burman, Austroasiatic, Andamanese, Other), prefixed onto
each label since Streamlit's `selectbox` has no native option-group support.
Edit `ETHNICITY_OPTIONS` in `app.py` to adjust the list.

## Testing notes

The full form flow (fill every field → SUBMIT → row appended to the Sheet)
was verified end-to-end with Streamlit's `AppTest` framework against the
live Google Sheet, then the test row was deleted so the sheet only contains
the header row.
