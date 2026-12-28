---
date: 2026-12-28
author: Neil Howell
domain: dependency-management
jira: QE-7758
research: .context/domains/dependency-management/research/archive/2026-12-28-flask-mysqldb-3-upgrade.md
status: complete
phases: 3
---

# QE-7758: RF Historic on flask-mysqldb 3.0 — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan phase by phase. Steps use checkbox (`- [x]`) syntax for tracking. Don't use virtual environments; run tests through docker compose.

## Overview
flask-mysqldb 3.0 checks for `MYSQL_USER` and `MYSQL_DB` inside `init_app`. RF Historic calls `MySQL(app)` at import time, before `main()` sets any config, so the app crashes on startup. Switch to the deferred `init_app` pattern, set `MYSQL_DB` and `MYSQL_CHARSET`, bump the pin, and ship it in a replacement PR for #183.

---

## Current State Analysis

*(Full details in the research artifact.)*

- `robotframework_historic/app.py:2`: `from flask_mysqldb import MySQL, MySQLdb`.
- `app.py:14`: `mysql = MySQL(app)` at module import. On 3.0 this raises `RuntimeError: MYSQL_USER cannot be None!`.
- `app.py:591-608` (`main`): sets `MYSQL_HOST`, `MYSQL_PORT`, `MYSQL_USER`, `MYSQL_PASSWORD` and `auth_plugin`, then calls `app.run`. It never sets `MYSQL_DB`; routes pick their database with `use_db()` (`USE <db>`, `app.py:560-561`).
- `tests/conftest.py:62-75` (`app_config`): imports `app`, then updates the config, so it hits the same import-time failure.
- 3.0 changes the default `MYSQL_CHARSET` from `utf8` to `utf8mb4`. The server is `latin1`.
- PR #183 (`dependabot/pip/pip-all-e6f4c00e91`) only bumps `requirements.txt:3`, and its branch is behind master (it still uses `mysql:5.7`).

## Desired End State

- `requirements.txt` pins `flask-mysqldb~=3.0.0`.
- The app module imports with no MySQL config set. `main()` and the test fixture each call `init_app` after setting the config.
- Client charset stays `utf8`, so behavior against the `latin1` server doesn't change.
- A replacement PR from branch `QE-7758` passes `lint`, `build-and-smoke` and CodeQL. #183 is closed in favor of it.

## What We're NOT Doing

- No move to `utf8mb4`, and no server charset changes.
- No global `MYSQL_CURSORCLASS`. Routes keep passing `DictCursor` per cursor.
- No route, SQL or template changes, so the lead-guard, SQL-parameterization and Jinja rules aren't affected.
- No change to how `MySQLdb` is imported (`app.py:2` keeps working on 3.0).
- No changes to `scripts/`, which use mysqlclient directly.

---

## Implementation Approach

**Approaches considered (decided 2026-12-28):**
1. **Deferred `init_app` (chosen).** `mysql = MySQL()` at module level, with `mysql.init_app(app)` called after the config is set, in `main()` and in the test fixture. This is the standard Flask extension pattern, and it keeps 3.0's check for missing config useful.
2. Placeholder `MYSQL_USER`/`MYSQL_DB` defaults set before `MySQL(app)`. Smallest diff, but it silences the 3.0 check and leaves the import order fragile. Rejected.
3. Pin to 2.x and ignore 3.x in Dependabot. No code risk, but it only puts the problem off. Rejected.

**Decisions:**
- `MYSQL_DB = "robothistoric"`. It always exists (the publisher and `wait_for_db` rely on it), and every route still runs `USE` before it queries.
- `MYSQL_CHARSET = "utf8"`, which keeps the 2.0 behavior (decided 2026-12-28).
- A replacement PR from branch `QE-7758` off current master, because #183 is behind master.

---

## Phase 1: Deferred init and config (branch `QE-7758`)

### Changes Required

**File:** `tests/test_smoke.py`
- [x] Add `test_app_module_imports_without_mysql_config`. It runs `subprocess.run([sys.executable, "-c", "import robotframework_historic.app"], capture_output=True)` and asserts `returncode == 0`, with `"cannot be None"` not in stderr. This guards the import-time regression.

**File:** `requirements.txt`
- [x] `:3`: `flask-mysqldb~=3.0.0`

**File:** `robotframework_historic/app.py`
- [x] `:14`: `mysql = MySQL()`
- [x] In `main()`, after the existing `MYSQL_*` assignments, add `app.config["MYSQL_DB"] = "robothistoric"` and `app.config["MYSQL_CHARSET"] = "utf8"`, then `mysql.init_app(app)`. All of this goes before `app.run`.

**File:** `tests/conftest.py`
- [x] In `app_config`, add `MYSQL_DB="robothistoric"` and `MYSQL_CHARSET="utf8"` to the `app.config.update(...)` call, then call `mysql.init_app(app)` (import `mysql` alongside `app`) before `return app`.

### Steps
- [x] Write the test first. Build with `requirements.txt` already on `~=3.0.0`: `docker compose build rfhistoric tests; docker compose up -d; docker compose --profile test run --rm tests`.
  Expected: the new test **fails** (and the fixture fails at import time).
- [x] Make the `app.py` and `conftest.py` changes, then rebuild and rerun the same commands.
  Expected: exit 0, with the same pass count as master plus 1.
- [x] `uvx ruff@0.17.8 check .; uvx ruff@0.17.8 format --check .`
  Expected: both pass.
- [x] Commit: `fix(QE-7758): defer flask-mysqldb init_app for 3.0 compatibility`

### Success Criteria

#### Automated Verification
- [x] The full pytest suite passes in compose, including the new import test.
- [x] `docker compose logs rfhistoric` shows no `RuntimeError`, and has no `MYSQL_PASSWORD` warning when a password is supplied.

#### Manual Verification (unauthenticated first)
- [x] Unauthenticated: `(Invoke-WebRequest http://localhost:5001/).StatusCode` returns `200`, and `/rf_full_data/dashboard` returns `200`.
- [x] Viewer session: `/register` returns `403`.
- [x] Lead session: `/register` returns `200`. Log in and log out, to cover a write to the `accounts` db.
- [x] Project and test names in the `rf_full_data` dashboard look the same as on master (charset check).
- [x] Tear down: `docker compose --profile test down -v`.

---

## Phase 2: Pre-PR Copilot review

- [x] Run VS Code "Review changes" or CLI `/review` on the diff against `master`. Start the prompt with: "Read every `.github/instructions/*.instructions.md` file that matches the changed files, and apply its Flag/Accept rules."
- [x] Fix each finding, or record why it was dismissed for the PR description.

---

## Phase 3: Replacement PR

- [x] Push `QE-7758` (`gh auth switch -u neiljhowell`, push, then switch back to `Neil-Howell_fortive`).
- [x] Open the PR using `.github/pull_request_template.md`. Reference QE-7758 and #183, and include the exact test and ruff commands with their results. Tick the Copilot review checkbox.
- [x] Comment on #183 that it is superseded, then close it. Dependabot won't reopen it, because the replacement pin matches.
- [x] Archive this plan and the research to `archive/`, with `status: complete`, in the same PR.

### Success Criteria
- [x] `lint`, `build-and-smoke`, `analyze (python)` and `analyze (actions)` all pass on the PR (AC2, AC3).

---

## Testing Strategy
- One new regression test for the module import. The existing suite run through the fixture covers connections on 3.0 against every db, including `USE` switching.
- `build-and-smoke` covers the real `main()` and Docker `CMD` path.

## Review Focus
1. **`init_app` missing in `main()`:** `mysql.connection` would fail on the first request. The smoke curl and the manual checks catch this.
2. **Charset drift:** `MYSQL_CHARSET` left unset would silently switch to `utf8mb4`. Check that it's set in both places.
3. **Default db side effects:** a query without a `USE` would now hit `robothistoric` instead of failing with "no database selected". This is acceptable, but worth noticing in review.
4. **Fixture order:** `init_app` must run after `config.update`, or 3.0 raises.

## Risks
- **mysqlclient builds from sdist on Python 3.14** (as in the #183 run). The build works today but is slow. A build break here is an image issue, not an issue with this change.
- **Unknown charset edge cases** with latin1 data. Mitigated by keeping `utf8`.

## External Dependencies
- Docker and docker compose, `uvx` for ruff `0.17.8`, and `gh` with the `neiljhowell` account for the push.
- GitHub Actions (`pr-build.yml`, `codeql.yml`).

## References
- Research: `.context/domains/dependency-management/research/2026-12-28-flask-mysqldb-3-upgrade.md`
- Dependabot PR #183, failing run 52321349276
