# Would You Rather

A Django game with 200+ questions across ten categories. Pick any mix of
categories, or none to get random questions from all of them.

## Run it

```powershell
py -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
Copy-Item .env.example .env   # then set the key, see Settings below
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

Set `DATABASE_URL` to use a PostgreSQL database such as Neon. If it's empty,
the game uses a local `db.sqlite3` file. Run `migrate` and `load_questions`
once for each database. Tests always use SQLite.

Debug mode is automatic. It is on for `manage.py runserver` and off when the
site is deployed behind a web server such as Gunicorn, so never use
`runserver` to host the public site.

When deploying, set `DJANGO_SECRET_KEY`, `DJANGO_ALLOWED_HOSTS` and
`DATABASE_URL` on the host
and serve the static files, which Django only does itself in debug mode.

## Accounts

Anyone can play as a guest, and refreshing the page keeps their place. A
guest's progress lasts for two weeks after they last played. Players who register keep their answers and total
across devices, and answers given as a guest move to the account on login.
There is no email address on accounts, so a forgotten password has to be reset
with `manage.py changepassword <username>` or in `/admin/`.

Under **History**, players see their past sessions and what they answered in
each. A session ends when they log out, stop playing for 30 minutes or start a
new one. Resetting a session removes its answers and votes.

Players can change their username and password, choose a light or dark theme (also from the
button in the bottom left of every page)
and set how long alerts stay on screen under **Account settings**, in the menu
behind their icon in the navbar. Guests can choose a theme and alert time from
the settings icon, and keep their choices if they register or log in.

After updating the code, run `manage.py migrate` to update the database.

## Moderators

Everyone who registers is a normal player. Moderators can also add, edit, hide
and delete questions, and add, edit and delete categories, at `/moderate/`. They
can't open `/admin/`. Deleting a category deletes its questions and their
votes. To make a registered player a moderator, or undo it:

```powershell
.venv\Scripts\python.exe manage.py moderator <username>
.venv\Scripts\python.exe manage.py moderator <username> --remove
```

Superusers can do the same in `/admin/` by changing a user's groups. The
Moderators group is created when you run `manage.py migrate`.

## Test users

| Username | Role |
|---|---|
| `testmod1` | Moderator |
| `testmod2` | Moderator |
| `testmod3` | Moderator |
| `testuser1` | Regular user |
| `testuser2` | Regular user |
| `testuser3` | Regular user |
| `testuser4` | Regular user |

They all use the password in `TEST_USER_PASSWORD` in `.env`. To create them, or
to reset their password and role, or to remove them and their votes:

```powershell
.venv\Scripts\python.exe manage.py test_users
.venv\Scripts\python.exe manage.py test_users --remove
```

Remove them before making the site public.

## Add or change questions

- On the site: moderators use the **Moderate** link, at `/moderate/`. They can
  add up to 20 questions at a time, and delete several questions or categories at once.
- In Django's admin: run `manage.py createsuperuser`, then go to `/admin/`.
- In the file: add to `game/data/questions.json` and re-run
  `manage.py load_questions --add-missing`. This also brings back bundled
  questions and categories that were deleted or reworded on the site.

## Test

```powershell
.venv\Scripts\python.exe manage.py test
```
