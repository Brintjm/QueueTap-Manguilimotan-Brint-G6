# QueueTap - Final Software Requirements Specification

**Version:** 1.0
**Date:** 2026-12-13
**System:** QueueTap Digital Queue Management System

## 1. Purpose

This specification describes the implemented QueueTap system for school offices.
It is intended for project evaluators, users, maintainers, and deployment
operators. It documents the current account and queue-management capabilities,
business rules, and production expectations.

## 2. Scope

QueueTap provides customer registration and sign-in, role-specific dashboards,
profile management, service-counter administration, digital queue tickets, and
a staff console for processing customers. The application is server-rendered
with Django templates and uses PostgreSQL for persistent application data.

The system does not provide appointment scheduling, payments, SMS/email
notifications, or multi-organization tenant management.

## 3. Users and permissions

| Actor | Capabilities |
|---|---|
| Anonymous visitor | Register and sign in |
| Customer | View their dashboard, active counters, own tickets and history; join or cancel an eligible own ticket; view and edit their own profile |
| Staff | View the staff dashboard; create, edit, activate/deactivate, and conditionally delete counters; call and process queue entries |
| Django administrator | Use the Django admin interface when authorized as a Django staff/superuser |

Authorization is enforced by server-side view checks. A customer cannot use a
modified URL to access another customer's ticket or profile.

## 4. Functional requirements

### Accounts

- **FR-01 Registration:** An anonymous visitor can create an active customer
  account by supplying a name, unique username, email, password, and matching
  password confirmation. Customer registration cannot select a privileged role.
- **FR-02 Authentication:** Users sign in with email and password. Inactive
  accounts cannot sign in. Logout is a POST action.
- **FR-03 Dashboards:** A customer is routed to the customer dashboard and staff
  to the staff dashboard. Users cannot access the other role's protected
  dashboard.
- **FR-04 Profile:** A signed-in user can view and update only their own name,
  email, contact number, and optional profile photo.

### Queue management

- **FR-05 Counter administration:** Staff can list, create, edit, activate or
  deactivate service counters. Counter deletion is a confirmed POST action and
  is rejected when queue history refers to that counter.
- **FR-06 Counter availability:** Customers can view active counters, current
  serving numbers, and the number of waiting tickets for the current local
  date.
- **FR-07 Queue entry:** A customer can join an active counter's queue for
  today and receive a sequential number. The system reports invalid actions
  with user-readable messages.
- **FR-08 Ticket tracking:** A customer can view their own ticket, its status,
  their waiting position, the number currently being served, and their queue
  history. A customer can cancel their own waiting ticket.
- **FR-09 Staff console:** Staff can call the next waiting ticket, start
  serving, complete, mark missed, or cancel an eligible ticket. The console
  displays queue state and counts.
- **FR-10 Feedback and errors:** Successful and rejected actions provide
  feedback. Invalid object IDs return not-found responses rather than
  unhandled exceptions. Non-debug deployments use custom 404 and 500 pages.

## 5. Business rules

- Email addresses are normalized to lowercase and unique; usernames are
  unique.
- Public registration always creates a `CUSTOMER` role. Staff role assignment
  is limited to privileged setup paths.
- A customer may have at most one active ticket per counter per day.
- Queue numbers are unique for a counter and queue date, positive, and are not
  reused after cancellation.
- Only active counters accept new customers.
- Queue progression is `WAITING -> CALLED -> SERVING -> COMPLETED`.
  Staff may mark a called ticket `MISSED`; eligible active tickets may be
  cancelled under role-specific rules.
- At most one ticket per counter and date can be in `CALLED` status and at most
  one can be in `SERVING` status.
- Customers may cancel only their own waiting ticket. Staff may perform the
  staff-authorized queue transitions.
- Counters with historical queue entries cannot be deleted; they may instead
  be deactivated.
- State changes and multi-step account/counter operations use server-side
  validation and transactional/database protections.

## 6. External interface requirements

- The user interface is accessible through a modern web browser.
- Forms use Django CSRF protection and display validation feedback.
- Production static assets are collected and served through WhiteNoise.
- The production application is served by Gunicorn over a public HTTPS
  endpoint and connects to hosted PostgreSQL. SQLite and a developer laptop
  database are not production options.

## 7. Quality and security requirements

- Production configuration must set `DEBUG=False`; `SECRET_KEY` and database
  credentials must be environment variables, never committed to source.
- Production `ALLOWED_HOSTS` and `CSRF_TRUSTED_ORIGINS` must include the
  deployment hostname and HTTPS origin.
- Protected customer/staff operations require authentication and correct role.
- Updates and deletes must use POST; POST forms must include CSRF tokens.
- The ORM, input validation, model constraints, and transactions protect
  persistent data integrity.
- Invalid URLs and unavailable records must fail safely without exposing
  stack traces in production.
- The hosted database must be PostgreSQL and migrations must be applied before
  serving the application.
- Automated Django tests are run with `python manage.py test`.

## 8. Acceptance checks

The release is acceptable when:

1. Registration, login, logout, role dashboards, and own-profile editing work.
2. Staff can manage counters and process a queue; customers can join, track,
   cancel eligible tickets, and view history.
3. Authorization, validation, method restrictions, CSRF, and error pages work
   as specified.
4. The automated test suite passes.
5. The public deployment uses HTTPS, `DEBUG=False`, hosted PostgreSQL,
   environment-based secrets, production static serving, and a production
   server; demo accounts and sample queue data are available.

## 9. Deployment status and assumptions

The repository contains a Render Blueprint configured for the `main` branch,
hosted PostgreSQL via `DATABASE_URL`, migrations, static collection, Gunicorn,
and demo data. The live deployment is **not yet verified**: a public URL
requires an authorized hosting account, a hosted PostgreSQL project, and the
provider environment variables. Free tiers may sleep or pause; a suitable
service tier must be selected to meet the required grading-period availability.

The repository does not include a detailed PD2 outstanding-issues list. This
specification describes implemented behavior but cannot attest to issues
documented only in a separate PD2 report.
