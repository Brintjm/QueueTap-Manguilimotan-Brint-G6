# QueueTap

Digital queue management for school offices (Django + templates, PostgreSQL only).
Phase 1: accounts (registration, login, role dashboards, profile). Queues/counters come in Phase 2.

## Setup

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env          # then edit; .env is gitignored
createdb queuetap             # or any DB name matching DB_NAME
python manage.py migrate
python manage.py create_staff # prompts for email, username, full name, password
python manage.py runserver
```

Configuration is read from `.env` (python-dotenv) or the process environment:
`SECRET_KEY` (required), `DEBUG`, `ALLOWED_HOSTS` (comma separated),
`DB_NAME` (required), `DB_USER`, `DB_PASSWORD`, `DB_HOST`, `DB_PORT`.
PostgreSQL is the only supported database. Uploaded photos go to `media/` (served only when `DEBUG=True`).

`create_staff` accepts `--email --username --full-name`; the password is prompted
(not echoed) or read from the `STAFF_PASSWORD` env var.

## Roles

- **CUSTOMER**: created via registration only (role is always forced to CUSTOMER, active).
- **STAFF**: created only via `create_staff` or the Django admin. Staff pages return 403 to customers and vice versa.
- Sign-in uses **email** (`USERNAME_FIELD=email`); `username` is kept as a unique handle. Emails are stored lowercase. Inactive accounts cannot sign in.

## URLs

| URL | Access |
|---|---|
| `/` | redirects to role dashboard (or login) |
| `/register/`, `/login/` | anonymous |
| `/logout/` | POST only |
| `/dashboard/` | CUSTOMER |
| `/staff/` | STAFF |
| `/profile/`, `/profile/edit/` | any signed-in user (own profile) |
| `/admin/` | Django admin (superusers/staff flag) |

## Tests

```bash
python manage.py test   # needs DB_* env; Django creates a test_<DB_NAME> database
```
