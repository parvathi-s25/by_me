# Manual steps

## 1. Revoke the old Groq key (important)

**Why:** the key was stored in plain text in `settings.py`, so anyone with a copy of the folder may have it. It is still
in your local, git-ignored `local_settings.py`.

1. Open https://console.groq.com/keys, delete the old key and create a new one.
2. In PowerShell, in the folder with `manage.py`:

```powershell
Copy-Item .env.example .env
notepad .env
```

3. Put the new key after `GROQ_API_KEY=` and save.
4. Delete the `GROQ_API_KEY` line from `AgenticAIRiskGovernance\local_settings.py`.

The app also works without a key; it then uses the local summary.

## 2. Use the prepared Python environment

**Why:** the new packages are installed there, not in the system Python.

```powershell
& "$HOME\.venvs\agentic-ai\Scripts\Activate.ps1"
python manage.py runserver
```

If PowerShell blocks the script, run this first (current window only):
`Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass`

## 3. Optional: Python 3.11

**Why:** the project targets 3.11, but only 3.14 is installed, so nothing was run on 3.11.

```powershell
winget install Python.Python.3.11
py -3.11 -m venv "$HOME\.venvs\agentic-ai-311"
& "$HOME\.venvs\agentic-ai-311\Scripts\Activate.ps1"
pip install torch --index-url https://download.pytorch.org/whl/cpu
pip install -r requirements.txt
python manage.py test
```

## 4. Other computers: update packages and database

**Why:** the UI phase added `reportlab`, and the database changed (migrations 0004 and 0005). On this PC both are done. Every other copy of
the project needs these commands, otherwise its pages fail.

```powershell
pip install -r requirements.txt
python manage.py migrate
```

## 5. Later: delete the database backups

`db.backup-before-0003.sqlite3` and `db.backup-before-ui.sqlite3` contain user data. Delete them once you have checked that the
app works.
