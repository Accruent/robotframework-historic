---
date: 2026-12-28
author: Neil Howell
domain: dependency-management
jira: QE-7758
scope: "requirements.txt, robotframework_historic/app.py, tests/conftest.py, Dockerfile, .github/workflows/pr-build.yml"
status: complete
---

# Research: RF Historic on flask-mysqldb 3.0
## Jira: QE-7758 — Fix RF Historic for flask-mysqldb 3.0 (Dependabot PR #183)

### Research Question
What do we need to know to fix QE-7758: make RF Historic work with flask-mysqldb 3.0 so that Dependabot PR #183 passes CI?

### Summary
PR #183 changes only `requirements.txt` (`flask-mysqldb~=2.0.0` to `~=3.0.0`). The `build-and-smoke` job fails because the `rfhistoric` container exits at import time with `RuntimeError: MYSQL_USER cannot be None!`. In flask-mysqldb 3.0.0, `MySQL.init_app()` checks that `MYSQL_USER` and `MYSQL_DB` are set unless `MYSQL_READ_DEFAULT_FILE` is set. RF Historic calls `MySQL(app)` at module level (`app.py:14`), before `main()` puts the CLI arguments into `app.config` (`app.py:595-601`). The app never sets `MYSQL_DB`. It switches databases per request with `use_db()` (`USE <db>`). So both required keys are `None` when the check runs. The pytest fixture (`tests/conftest.py:62-75`) imports `app` and then sets config, so it fails the same way at import.

---

### Detailed Findings

#### 1. Ticket Scope and Acceptance Criteria (Jira)
- Status: Develop, assignee Neil Howell.
- Scope: `robotframework_historic/app.py`, requirements/setup pins, tests, CI as needed.
- AC:
  1. Find the root cause of the app startup failure with flask-mysqldb 3.0.
  2. Update the app code (or pin the version with a reason) so that `build-and-smoke` and pytest pass.
  3. Open PR #183 or a replacement PR, and make sure its checks pass.

#### 2. PR #183 and the CI Failure
- Head branch `dependabot/pip/pip-all-e6f4c00e91`. Merge state `BLOCKED`.
- Checks: `lint`, CodeQL, and `analyze (actions|python)` pass. `build-and-smoke` fails (run 52321349276).
- The diff changes only `requirements.txt` line 3.
- The image build installs `flask-mysqldb-3.0.0` and `mysqlclient-2.3.2` (built from sdist on Python 3.14).
- Container log:
  ```
  rfhistoric-1 |     mysql = MySQL(app)
  rfhistoric-1 |   File ".../flask_mysqldb/__init__.py", line 16, in __init__
  rfhistoric-1 |   File ".../flask_mysqldb/__init__.py", line 49, in init_app
  rfhistoric-1 |     raise RuntimeError(f"{option} cannot be None!")
  rfhistoric-1 | RuntimeError: MYSQL_USER cannot be None!
  ```
- `curl --retry 30` against `http://localhost:5001/` then exits with code 7 (connection refused).
- The PR run pulled `mysql:5.7`. Master's `docker-compose.yml:6` is now `mysql:8.0`, so the PR branch is behind master (`a03727d`).

#### 3. flask-mysqldb 3.0.0 `MySQL` Class (from the PyPI wheel)
- `__init__(app)` calls `init_app(app)` right away when an app is passed.
- `init_app` sets defaults for every `MYSQL_*` key, including `MYSQL_USER=None`, `MYSQL_DB=None`, `MYSQL_PASSWORD=None`, and `MYSQL_READ_DEFAULT_FILE=None`. Then:
  - If `MYSQL_READ_DEFAULT_FILE` is `None`, it raises `RuntimeError` when `MYSQL_USER` or `MYSQL_DB` is `None`.
  - It logs a warning if `MYSQL_PASSWORD` is falsy.
  - It registers `teardown` with `app.teardown_appcontext`.
- `connect` reads `current_app.config` on each new connection. It only passes keys that are truthy (host, user, passwd, db, port, ...). `MYSQL_CURSORCLASS` must be a string that names a class in `MySQLdb.cursors`. `MYSQL_CUSTOM_OPTIONS` must be a dict.
- `connection` caches the connection on `g.mysql_db`. `teardown` closes it.
- `__all__ = ["MySQL"]`. The module still runs `import MySQLdb` at the top.

#### 3a. Differences from 2.0.0 (from the sdist)
- 2.0.0 sets the same `setdefault` keys but has **no** `raise` for missing `MYSQL_USER`/`MYSQL_DB`, so the current import order worked.
- `MYSQL_CHARSET` default changed from `"utf8"` (2.0.0) to `"utf8mb4"` (3.0.0). The servers use `latin1` (`docker-compose.yml:7`). The app does not set `MYSQL_CHARSET`.
- 3.0.0 adds the empty-password warning and type checks on `MYSQL_CURSORCLASS`/`MYSQL_CUSTOM_OPTIONS`.

#### 4. RF Historic App Usage (`robotframework_historic/app.py`)
- `app.py:2` — `from flask_mysqldb import MySQL, MySQLdb`. This works because the module imports `MySQLdb`, but `MySQLdb` is not in `__all__`.
- `app.py:12-14` — `app = Flask(...)`, then `mysql = MySQL(app)` at import time.
- `app.py:58` — `mysql.connection.cursor(MySQLdb.cursors.DictCursor)`. `app.py:356` — `except MySQLdb.Error`.
- `app.py:560-561` — `use_db(cursor, db_name)` runs `USE <db>`. Routes call it for `robothistoric`, `accounts`, or a project db (`app.py:21,59,100,138,190,...`). No `MYSQL_DB` is set anywhere.
- `app.py:591-608` — `main()` parses args and sets `MYSQL_HOST`, `MYSQL_PORT`, `MYSQL_USER`, `MYSQL_PASSWORD`, and a non-flask-mysqldb key `auth_plugin`. `MYSQL_CURSORCLASS` is commented out ("This cause issues"). Then it sets a random `secret_key` and calls `app.run`.

#### 5. Entry Points and Config Sources
- `Dockerfile:18` — `CMD rfhistoric -s "${SQLHOST}" -t "${PORT}" -u "${USERNAME}" -p "${PASSWORD}" -a "${FLASKHOST}"`. Config comes only from CLI args, never from Flask env config.
- `robotframework_historic/args.py` — defines `--sqlhost`, `--sqlport` (default `3306`), `--username`, `--password`, and the app host.
- `tests/conftest.py:62-75` — the `app_config` fixture imports `app` (which triggers `MySQL(app)`), then runs `app.config.update(MYSQL_HOST, MYSQL_PORT, MYSQL_USER, MYSQL_PASSWORD, TESTING=True)`.
- Scripts (`scripts/migrate_*.py`, `scripts/rollback_*.py`) and `tests/conftest.py:5-6,21` use `MySQLdb` (mysqlclient) directly, not flask-mysqldb.

#### 6. CI
- `.github/workflows/pr-build.yml:43-45` — the `build-and-smoke` step curls `localhost:5001/` with 30 retries, 2 s apart.
- `lint` runs ruff 0.17.8.

---

### Code References
- `requirements.txt:3` — `flask-mysqldb~=2.0.0` (PR #183: `~=3.0.0`)
- `robotframework_historic/app.py:2` — imports `MySQL, MySQLdb` from flask_mysqldb
- `robotframework_historic/app.py:14` — `mysql = MySQL(app)` at module import
- `robotframework_historic/app.py:58` — `DictCursor` passed per cursor
- `robotframework_historic/app.py:356` — `except MySQLdb.Error`
- `robotframework_historic/app.py:560-561` — `use_db()` helper
- `robotframework_historic/app.py:591-608` — `main()` config assignment and `app.run`
- `tests/conftest.py:62-75` — `app_config` fixture sets config after import
- `Dockerfile:18` — container CMD with CLI args
- `.github/workflows/pr-build.yml:43-45` — smoke curl
- `flask_mysqldb/__init__.py` (3.0.0) — `init_app` validation, lines ~45-51

### Architecture Patterns
- A single module-level Flask `app` and `mysql` extension. Config comes from CLI args in `main()`, after import.
- No default database. Each request picks its db with `USE`.
- Per-cursor `DictCursor` instead of the global `MYSQL_CURSORCLASS`.
- Tests configure the same module-level `app` object after importing it.

### Constraints Discovered
- 3.0 validation runs inside `init_app`, so the required config must be in place before `MySQL(app)` / `init_app` is called.
- `MYSQL_DB` is required by 3.0 but has no counterpart in the app. Any value set becomes the connection's default db until `USE` runs.
- `MYSQL_READ_DEFAULT_FILE` skips the check but means a MySQL option file must exist.
- The app connects to several databases (`robothistoric`, `accounts`, per-project dbs).
- Lead-guard, SQL-parameterization, and Jinja rules in `.github/instructions/` apply to any `app.py` change.
- The PR #183 branch is behind master (it uses `mysql:5.7`), so it needs a rebase or a replacement PR.

### Potential Approaches
- Create the extension without an app (`mysql = MySQL()`) and call `mysql.init_app(app)` after config is set, in `main()` and in the test fixture.
- Set placeholder `MYSQL_USER`/`MYSQL_DB` defaults on `app.config` before `MySQL(app)`. `MYSQL_DB` could be an existing database such as `robothistoric` or `accounts`.
- Keep `flask-mysqldb~=2.0.0` and ignore the 3.x update in Dependabot, with a reason.
- Optionally import `MySQLdb` directly instead of through `flask_mysqldb`.

### Open Questions
- Which `MYSQL_DB` value is safe, given that every route runs `USE`? Does any query rely on there being no default db?
- Does `app.config.update(...)` in conftest need to move before import, or should the fixture call `init_app`?
- Should the fix rebase PR #183, or go in a replacement PR from a QE-7758 branch?
- Does the client charset change (`utf8` to `utf8mb4`) change how stored data reads back or writes against the latin1 server? This can only be confirmed by running pytest against the seeded db.
