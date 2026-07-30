# 🧢 Football Cap Collection

A local, single-user desktop-style app to catalogue your football (soccer) club
cap collection. Upload a cap photo, let Google Gemini draft the club's details,
review and correct them, then save. A dashboard shows your collection by
geography and a few other cuts.

Runs entirely on your machine: Streamlit UI, a local SQLite file, photos stored
on disk. No server, no cloud database, no login.

## Stack

- **UI + dashboard:** Streamlit
- **Database:** SQLite via the stdlib `sqlite3` (no ORM)
- **AI vision:** Google Gemini via the unified `google-genai` SDK (`gemini-2.5-flash`)
- **Config:** python-dotenv

## Setup (Windows, no admin rights)

From the `cap_catalogue/` folder:

```powershell
# 1. Create and activate a virtual environment (you do this yourself)
python -m venv .venv
.\.venv\Scripts\Activate.ps1

# 2. Install dependencies
pip install -r requirements.txt

# 3. Add your Gemini API key
copy .env.example .env
#   then edit .env and set GEMINI_API_KEY=...   (key from https://aistudio.google.com/apikey)

# 4. Run
streamlit run app.py
```

Streamlit opens the app in your browser (usually http://localhost:8501).

## How it works

**Add Cap tab**
1. Upload a cap photo.
2. Click **Identify with AI** — Gemini returns a draft: club name, city /
   region / country / continent, founded year, stadium, a list of honours, and a
   couple of fun facts. (You can also skip AI and type everything by hand.)
3. Every field is shown in an editable form. **Treat the AI output as guesses** —
   title counts and founding years in particular are often wrong. Correct
   anything you like.
4. Optionally add a stadium photo, an acquired date, and notes.
5. Click **Save**. Only now is anything written to the database.

**Dashboard tab**
- Total caps, distinct clubs, total major titles across the collection, oldest club.
- Caps broken down by continent, country, and region/state (bar charts + tables).
- Collection depth (caps per club) and top countries.

## Files

| File | Purpose |
|------|---------|
| `app.py` | Streamlit UI (Add Cap + Dashboard) |
| `db.py` | SQLite schema init + all queries (no ORM) |
| `gemini.py` | The Gemini vision call → parsed club draft |
| `requirements.txt` | Python dependencies |
| `.env.example` | Template for your `.env` |
| `.gitignore` | Keeps secrets, DB, venv, and photos out of git |

## Your data & backups

Git is for **code only**. These are deliberately gitignored:

- `.env` — your API key
- `caps.sqlite` — your collection database
- `photos/` — your cap and stadium images
- `.venv/`

**To back up your collection, copy two things:** the `caps.sqlite` file and the
`photos/` folder. That's your entire collection.

## Notes on the schema (v2-ready)

Three tables: `clubs`, `honours`, `caps`. `caps` is the *ownership unit* — v2
multi-user support is "add a `users` table + a `user_id` column on `caps`," not a
rewrite. Photos are stored as files on disk with only their relative path in the
DB; image bytes are never stored as BLOBs.
