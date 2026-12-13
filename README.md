# QueueTap

QueueTap is a Django-based digital queue management system for school offices.
It provides account registration and profiles, role-based dashboards, service
counters, customer queue tickets, and a staff queue console. PostgreSQL is the
only supported database.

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
`CSRF_TRUSTED_ORIGINS` (comma-separated HTTPS origins), and either `DATABASE_URL`
or the `DB_NAME`, `DB_USER`, `DB_PASSWORD`, `DB_HOST`, and `DB_PORT` settings.
Keep `DEBUG=False` outside local development; debug mode displays detailed
error pages. Uploaded profile photos use local `media/` storage by default.
For Render, the blueprint supports persistent private profile-photo storage
through Supabase's S3-compatible Storage API. Configure the storage variables
listed below; without them, profile photos use local ephemeral storage.

`create_staff` accepts `--email --username --full-name`; the password is prompted
(not echoed) or read from the `STAFF_PASSWORD` env var.

Seed the standard service counters without creating demo accounts:

```bash
python manage.py seed_counters
```

The command is safe to rerun. It creates any missing `Registrar`, `Cashier`,
and `Library` counters while leaving existing counter settings unchanged.

## Production deployment (Render + hosted PostgreSQL)

The repository includes a Render Blueprint in `render.yaml`. It deploys the
`main` branch, runs `collectstatic`, applies migrations, starts Gunicorn, and
seeds demo counters, role accounts, and a sample waiting ticket. Create a
hosted PostgreSQL database separately (for example, Supabase), then:

1. Connect the GitHub repository to Render and create a Blueprint from
   `render.yaml`.
2. In Supabase, create a private Storage bucket, enable its S3 protocol, and
   create S3 access keys. In Render, set `DATABASE_URL`,
   `AWS_STORAGE_BUCKET_NAME`, `AWS_ACCESS_KEY_ID`, `AWS_SECRET_ACCESS_KEY`,
   and `AWS_S3_ENDPOINT_URL` (the Supabase endpoint is
   `https://<project-ref>.supabase.co/storage/v1/s3`). Also set
   `DEMO_PASSWORD` to a strong demo-only password. Keep all credentials in
   provider environment settings; never commit them.
3. Keep the generated `SECRET_KEY` and `DEBUG=False`. Render supplies
   `RENDER_EXTERNAL_HOSTNAME`; settings add it to `ALLOWED_HOSTS` and
   `CSRF_TRUSTED_ORIGINS` and enable HTTPS-related security settings.
4. After the build succeeds, open the public `https://<service>.onrender.com`
   URL and verify registration/login, customer queueing, staff actions, static
   CSS, and a random invalid URL (custom 404). Demo accounts are
   `customer@queuetap.test` and `staff@queuetap.test`; both use the
   `DEMO_PASSWORD` supplied to Render. Share that password with graders
   separately, not in this repository.

The free hosting tiers have availability limitations: Render free web services
spin down after 15 minutes without traffic, and Supabase free databases can
pause after a week without activity. A free Render PostgreSQL database expires
after 30 days, so this blueprint intentionally does not create one. Use
appropriate paid service plans if uninterrupted availability through grading
is required. Render's free filesystem is ephemeral; profile-photo files may
be lost when the service restarts or redeploys unless persistent/object storage
is configured.

The deployment configuration is prepared, but a public URL is not available
until the repository is connected to a hosting account and valid hosted
database/demo-password environment variables are configured.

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

The configured PostgreSQL `DB_USER` must be allowed to create and drop test
databases. Use a development-only database role with this permission; do not
grant it to a production application role.

## Final project documents

- [Final SRS](FINAL_SRS.md)
- [Final SDD](FINAL_SDD.md)
