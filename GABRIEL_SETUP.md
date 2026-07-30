# 🧢 Take-over checklist (VS Code)

A step-by-step guide to get the Football Cap Collection app running on your
machine. Steps are ordered so each one unblocks the next — tick straight down.

## 1. Get the code
- [ ] Install [VS Code](https://code.visualstudio.com/) and [Git](https://git-scm.com/download/win) if not already present
- [ ] Clone the repo: `git clone https://github.com/Gabims17/cap-catalogue.git`
- [ ] In VS Code: **File → Open Folder →** select the cloned `cap-catalogue` folder

## 2. VS Code extensions (Extensions panel, Ctrl+Shift+X)
- [ ] **Python** (Microsoft) — required
- [ ] **Pylance** (Microsoft) — autocomplete / type hints
- [ ] *(optional)* **SQLite Viewer** — to browse `caps.sqlite` once data exists

## 3. Python + virtual environment
- [ ] Confirm Python is installed: in the VS Code terminal (Ctrl+`) run `py --version` (needs 3.10+)
- [ ] Create the venv: `py -m venv .venv`
- [ ] Activate it: `.\.venv\Scripts\Activate.ps1`
  - If blocked by *"running scripts is disabled"*: run `Set-ExecutionPolicy -Scope Process Bypass`, then re-run activate
- [ ] Prompt should now show `(.venv)`

## 4. Point VS Code at the venv
- [ ] **Ctrl+Shift+P → "Python: Select Interpreter"** → pick the one inside `.venv` (path ends in `.venv\Scripts\python.exe`)

## 5. Install dependencies
- [ ] `pip install -r requirements.txt`

## 6. Add your Gemini API key (your own)
- [ ] Get a key at https://aistudio.google.com/apikey
- [ ] `copy .env.example .env`
- [ ] Open `.env`, set `GEMINI_API_KEY=<your key>`, save
- [ ] ⚠️ Never commit `.env` — it is already gitignored; keep it that way

## 7. Run the app
- [ ] `streamlit run app.py`
- [ ] Browser opens at http://localhost:8501

## 8. Verify end-to-end
- [ ] **Add Cap** tab: upload a cap photo → **Identify with AI** → a draft fills in (confirms the key + Gemini work)
- [ ] Edit a field, click **Save** → success message
- [ ] **Dashboard** tab: the saved cap appears in the totals / charts (confirms the DB works)

## 9. Read before changing anything
- [ ] Read `README.md` (run steps + data-model notes)
- [ ] Know the layout: `app.py` = UI, `db.py` = database, `gemini.py` = AI call
- [ ] **Backups = copy `caps.sqlite` + the `photos/` folder.** Git is code-only; your data is never pushed.
