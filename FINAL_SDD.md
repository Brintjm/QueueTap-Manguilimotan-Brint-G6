# QueueTap - Final Software Design Description

**Version:** 1.0
**Date:** 2026-12-13
**System:** QueueTap Digital Queue Management System

## 1. Architecture overview

QueueTap is a server-rendered Django application. Browser requests are routed
through Django URL configuration to account or queue views; views validate
requests and enforce access roles, use Django forms and the ORM, and render
templates or return JSON for ticket polling. PostgreSQL stores user, counter,
and queue-entry records.

```text
Browser (HTTPS)
    |
    v
Render web service: Gunicorn -> Django middleware -> URL/view
    |                                      |             |
    |                                      |             +-> templates / JSON
    |                                      +-> accounts and queueing services
    +-> WhiteNoise static assets
    |
    v
Hosted PostgreSQL (DATABASE_URL)
```

## 2. Technology and repository structure

- Python 3.13 and Django 5.2
- PostgreSQL with Psycopg 3
- Django templates and static CSS
- Gunicorn WSGI server for hosted execution
- WhiteNoise for collected static files
- `config/`: project settings, root URLs, and WSGI entry point
- `accounts/`: custom user model, registration/profile forms, role checks,
  account views, and migrations
- `queueing/`: counter/ticket models, forms, queue transition services, views,
  management commands, and migrations
- `templates/`: shared, account, queue, and custom 404/500 pages
- `static/`: source CSS collected into `staticfiles/` during deployment

## 3. Main components

### Configuration and request handling

`config/settings.py` loads local `.env` values for development and reads
deployment values from the process environment. It accepts either a
PostgreSQL `DATABASE_URL` or discrete local `DB_*` values. In Render, the
platform-provided `RENDER_EXTERNAL_HOSTNAME` is added to allowed hosts and to
trusted HTTPS origins. HTTPS proxy awareness and secure cookie/redirect
settings are enabled for a Render deployment.

`config/urls.py` routes account and queue URLs and selects Django's standard
error handlers, which render the project's custom error templates when
`DEBUG=False`.

### Accounts

`accounts.User` extends Django's `AbstractUser` with full name, unique email,
role, contact number, and optional profile photo. Email is the authentication
identifier. Registration forces the customer role; role-based decorators
protect dashboards and staff/customer operations. Profile operations use the
authenticated request user rather than a URL-supplied user ID.

### Queue domain

`ServiceCounter` stores a unique name, description, and active flag. A
database check prevents an empty counter name.

`QueueEntry` references its customer and service counter, stores queue date,
number, status, and transition timestamps, and optionally references the staff
member who called it. Foreign-key deletion behavior protects referenced users
and counters. Database constraints enforce positive and unique queue numbers,
valid statuses, one active ticket per customer/counter/day, and at most one
called or serving ticket per counter/day.

`queueing.services` is the state-transition boundary. Views request transitions
from the service layer rather than directly changing queue status. Transactions,
row locks, guarded updates, and named-constraint error mapping protect
concurrent queue actions.

## 4. Queue state flow

```text
Join -> WAITING -> CALLED -> SERVING -> COMPLETED
                    |          |
                    v          v
                  MISSED     CANCELLED

WAITING may be cancelled by its owner or staff.
CALLED/SERVING cancellation is staff-authorized.
```

All transitions validate the actor role and current state. Transition times
are recorded on the entry. A lost race or invalid state is reported as a
safe user-facing error and does not create a success-shaped response.

## 5. Request and access design

| Request group | Access control | Mutation method |
|---|---|---|
| Registration and login | Anonymous; authenticated registration redirects | POST |
| Customer dashboard, counters, tickets, history | Authenticated customer | Join/cancel POST; reads GET |
| Staff dashboard, counters, console | Authenticated staff role | Create/edit form POST; toggle/delete/queue actions POST |
| Profile | Any authenticated user, restricted to own account | Edit POST |
| Ticket status polling | Authenticated customer, restricted to own ticket | GET, read-only |

Protected mutations use Django CSRF middleware and template tokens. Object
lookups use owner-filtered queries or 404-producing lookups. The server, not
template visibility, enforces roles.

## 6. Data flow

1. Registration validates fields and password policy, normalizes email, and
   creates a customer account transactionally.
2. A customer selects an active counter. The queue service locks the counter,
   checks for an existing active ticket, selects the next daily number, and
   inserts a waiting entry.
3. Staff console actions call the queue service. State transitions validate
   role/state and update the status and timestamp transactionally.
4. Dashboard and console pages query counters and queue summaries; ticket
   pages filter entries to the signed-in customer.
5. Successful POST actions redirect to a GET page; invalid input or conflicts
   return a form/error message without persisting an invalid transition.

## 7. Production deployment design

The root `render.yaml` defines a Render Python web service on the `main`
branch. Its build installs dependencies, collects static assets, applies
database migrations, and runs the idempotent `seed_demo` command. Gunicorn
serves `config.wsgi:application`; the health check targets `/login/`.

Required Render environment variables:

| Variable | Purpose |
|---|---|
| `SECRET_KEY` | Generated by Render; Django signing and session security |
| `DEBUG` | Explicitly `False` |
| `DATABASE_URL` | Hosted PostgreSQL connection URL, stored as a secret |
| `DEMO_PASSWORD` | Secret demo-only password used for seeded customer/staff accounts |
| `AWS_STORAGE_BUCKET_NAME` | Private Supabase Storage bucket for profile photos |
| `AWS_ACCESS_KEY_ID`, `AWS_SECRET_ACCESS_KEY` | Supabase S3-compatible Storage credentials |
| `AWS_S3_ENDPOINT_URL` | Supabase Storage S3 endpoint |
| `AWS_S3_REGION_NAME` | Storage signing region, configured as `ap-south-1` for the project |
| `RENDER_EXTERNAL_HOSTNAME` | Supplied by Render; used for host and HTTPS-origin allowlists |

The blueprint intentionally does not create Render's free PostgreSQL database,
which expires after 30 days. A separate hosted PostgreSQL service such as
Supabase is required. Free Render web services spin down when idle; Supabase
free databases can pause after inactivity. These limits prevent a guarantee of
continuous availability without an appropriate service plan.

The Render filesystem is ephemeral. Static files are reproducibly collected
into `staticfiles/` and served by WhiteNoise. The default profile-photo storage
is the local filesystem; the Render Blueprint is prepared to use a private
Supabase Storage bucket through its S3-compatible API when the bucket name,
endpoint, and access keys are configured. S3 query-string signing is enabled
for private-object reads.

The repository contains deployment configuration, but no provider account,
database URL, demo password, or live URL has been supplied. Therefore the
online deployment and public-browser acceptance checks remain pending and are
not represented as completed.

## 8. Verification

Run local checks with:

```text
python manage.py check
python manage.py makemigrations --check --dry-run
python manage.py test
```

The deployment build additionally runs `collectstatic`, `migrate`, and
`seed_demo`. Verify the deployed URL over HTTPS, confirm CSS loads, test both
demo roles and customer/staff queue flows, and request a random invalid URL to
confirm the custom 404 response.
