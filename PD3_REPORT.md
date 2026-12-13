# PD3 Hardening Report

## Changes

- Added a database check constraint preventing blank service-counter names.
- Made counter deletion transactional and serialized against queue joins.
- Added confirmation prompts before counter deletion and ticket cancellation.
- Added explicit HTTP method restrictions for read and form views.
- Hardened queue service role checks against invalid actors.
- Handled duplicate-email and duplicate-counter races without returning a
  database traceback to the user.
- Optimized customer and staff counter summaries to avoid per-counter queries.
- Added custom 404 and 500 pages for non-debug deployments.
- Added tests for those cases and documented test-database permissions.

## Verification

- `manage.py check`: passed.
- `makemigrations --check --dry-run`: passed.
- Full Django suite: all 118 tests passed on PostgreSQL.
- The local development role required `CREATEDB` for Django's temporary test
  database. Do not grant that privilege to a production application role.

## PD2 Outstanding Issues

The repository's `PROGRESS.md` records Phase 1 and Phase 2 as complete, but does
not include an outstanding-issues list. A separate PD2 report is required to
confirm and resolve any issues not documented in this repository.
