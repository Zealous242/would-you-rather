# Would You Rather

A Django game with 200 questions across ten categories. Pick any mix of
categories, or none to get random questions from all of them.

## Run it

```powershell
py -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
.venv\Scripts\python.exe manage.py migrate
.venv\Scripts\python.exe manage.py load_questions
.venv\Scripts\python.exe manage.py runserver
```

Then open http://127.0.0.1:8000/.

## Settings

Copy `.env.example` to `.env`, then set `DJANGO_SECRET_KEY` to the output of:

```powershell
.venv\Scripts\python.exe -c "import secrets; print(secrets.token_urlsafe(50))"
```

Without a `.env`, the game runs with development defaults.

## Add or change questions

- In the browser: run `manage.py createsuperuser`, then go to `/admin/`.
- In the file: add to `game/data/questions.json` and re-run
  `manage.py load_questions`, which adds only what is missing. Rewording a
  question in the file adds a new one, so edit existing wording in the admin.

## Test

```powershell
.venv\Scripts\python.exe manage.py test
```
