---
date: 2026-12-30
author: Neil Howell
domain: observability
jira: QE-7763
research: .context/domains/observability/research/archive/2026-12-30-version-system-info.md
status: complete
phases: 5
---

# QE-7763: Running Version, System Info Page and MySQL Support Alert — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan phase by phase. Steps use checkbox (`- [ ]`) syntax for tracking. Don't use virtual environments; run tests through docker compose. Work on branch `QE-7763` in this worktree.

## Overview
Add a home page footer that shows the version, commit, build date and "running since", plus a plain "maintenance due" marker when MySQL needs attention. Add a Leads-only `/system` page with build, MySQL and data details. Store the MySQL support dates in the repo, and stamp the commit and build date into the published image.

**Goal:** Anyone can see which build is running. Leads can see system details and get a warning before MySQL loses support.

**Architecture:** A new module, `robotframework_historic/system_info.py`, holds plain, testable functions: support dates, status calculation, build info and a safe reader. `app.py` adds the footer data in `index()` and a guarded `/system` route that renders a new standalone `system.html`. The build stamp comes from Docker `ARG`→`ENV`, set by the publish workflow.

**Tech Stack:** Flask 3.1, flask-mysqldb 3.0, Jinja, pytest 9 in docker compose, GitHub Actions, and ruff 0.17.8.

**Spec:** Jira QE-7763 and the research at `.context/domains/observability/research/2026-12-30-version-system-info.md`. The design decisions are recorded below, so there is no separate design doc.

---

## Current State Analysis

*(Full details in the research artifact. The research was checked against the code on 2026-12-30 and is accurate.)*

- `version.py:3`: `VERSION = "0.3.4"`. It sits outside the package, but `pip install .` writes it to the package metadata (`importlib.metadata.version("robotframework-historic")`).
- `Dockerfile` and `.github/workflows/build-and-publish.yml:47-52` build with no build args, and `docker-compose.yml` `rfhistoric` uses `build: .` with no args.
- `app.py:18-25` `index()` renders `index.html` with `data` only. `app.py:574` `convert_utc_to_cst(items)` converts naive UTC datetimes inside rows to US/Central.
- `index.html` has a nav bar (Lead-only New User/New Project) and no page footer. It contains no "MySQL" text today. Templates are standalone, with no base template.
- Lead guard pattern: `if session.get("role") != "lead": return "Forbidden", 403`.
- `tests/test_access_control.py:7-16` `GUARDED` drives the parametrized 403 tests, and `:48-53` covers Lead GETs. The `pr-build.yml` smoke step checks route status codes.
- No route has the shape `/<one segment>`, so `/system` doesn't collide with project URLs (`/<db>/...`).
- `README.md:131` expects `66 passed`.

## Desired End State

- The home page footer shows, for everyone: `RF Historic v<version> · build <7-char sha | dev> · built <Central time | unknown> · running since <Central time>`. When MySQL status is `yellow`, `red` or `unknown`, it also shows a plain `maintenance due` badge. Non-Leads never see the MySQL version, status or support date.
- `GET /system` returns 403 for unauthenticated and Viewer sessions. Leads get 200 with the build details, MySQL version, status and support end date, last result received, project count, total database size, five largest projects, and Python, Flask and flask-mysqldb versions. Any item that can't be read shows `unknown`.
- Leads see a **System Info** nav button on the home page.
- Published images carry `GIT_COMMIT` (= `github.sha`) and `BUILD_DATE` (UTC ISO 8601). Local compose builds show `build dev`.
- `version.py` is `0.4.0`.

## What We're NOT Doing
- CPU, memory or pod health; MySQL minor version alerts; notifications; session logout on restart (out of scope in the ticket).
- No footer on pages other than the home page (the AC says "home page"), and no base-template refactor.
- No caching of the MySQL version. No JSON data file for the support dates.
- No `DOMAIN.md` for the observability domain.

---

## Decisions (agreed 2026-12-30)

**Approaches considered:**
1. **New `system_info.py` module plus routes in `app.py` (chosen).** It keeps the logic testable (status takes a `today` argument, so tests need no time-freezing library), and `app.py` gains only the route code.
2. Everything inline in `app.py`. This follows the "all routes in app.py" convention most literally, but it's harder to unit-test and makes the file bigger. Rejected.
3. A JSON support-date file plus a `context_processor`. It needs a `MANIFEST.in` change, and it would query MySQL on every page even though only the home page has the footer. Rejected.

**Decisions:**
- **Status thresholds use calendar months, inclusive.** For support end `E`: `red` if `today >= E − 6 months` (this includes past `E`); else `yellow` if `today >= E − 12 months`; else `ok`; `unknown` if the major version isn't listed or can't be read. For month subtraction, clamp the day to the last day of the target month (for example, Aug 31 − 6 months = Feb 28).
- **Support dates:** `"8.0": 2027-01-31` (Azure standard support), `"8.4": 2032-04-30` (MySQL community date; Azure hasn't published one). Production runs 8.4. Each entry stores its source next to the date, and `/system` shows that source so Leads can see when a date is provisional (decided 2026-12-30). When Azure publishes a date, it replaces the community date (see the README step in Phase 4). The key is `major.minor`, parsed from `SELECT VERSION()` (`"8.0.39-azure"` → `"8.0"`).
- **Route path:** `/system`.
- **Version bump:** `0.3.4` → `0.4.0` (minor, because it's a new feature), so the publish doesn't overwrite the `:0.3.4` rollback target.
- **Commit display:** the 7-character short SHA, linked to `https://github.com/Accruent/robotframework-historic/commit/<full sha>`. An empty or missing `GIT_COMMIT` shows `build dev` with no link.
- **MySQL check for the footer:** run `SELECT VERSION()` on every home page load, with no caching. It's cheap, and a server upgrade shows up right away.
- **Database size:** the total for `robothistoric` plus the project schemas listed in `robothistoric.TB_PROJECT`. The five largest projects come from the same set, excluding `robothistoric`.
- **Times:** `BUILD_DATE` and "running since" are stored in UTC and shown in US/Central with `%b %d %Y %I:%M %p %Z` (the same format as `index.html`). A `BUILD_DATE` that can't be parsed shows `unknown`.
- **Last result received:** `MAX(Last_Updated)` from `robothistoric.TB_PROJECT` (the parser updates it on every upload), shown in Central time.

## Global Constraints
- Lead route guard exactly as in `.github/copilot-instructions.md`. Template guard: `{% if session.get('role') == 'lead' %}`.
- SQL uses fixed text or DB-API parameters only. No identifiers are interpolated (`.github/instructions/sql-parameterization.instructions.md`).
- No `|safe`, `Markup` or autoescape changes (`.github/instructions/jinja-autoescape.instructions.md`).
- ruff `0.17.8`: `uvx ruff@0.17.8 check .` and `uvx ruff@0.17.8 format --check .`.
- Unauthenticated access is checked first for every access change.

## Review Focus
1. **MySQL details leaking to non-Leads.** The footer badge text must be generic. Test `test_footer_hides_mysql_details` (Phase 2) asserts that the unauthenticated and Viewer home pages contain no `MySQL` and no `8.0.`.
2. **Off-by-one at the boundaries.** The exact 12-month and 6-month days, and the support date itself, are pinned in Phase 1 tests.
3. **One failing query breaking `/system`.** Each item is read through `safe()`. Test `test_system_page_survives_unreadable_item` (Phase 2) covers this.
4. **Home page failing when the MySQL version can't be read.** The footer must fall back to `unknown`, which shows the marker. Test `test_footer_marker_when_version_unreadable` (Phase 2) covers this.
5. **Publish workflow left without build args.** Deployed builds would show "dev". This is checked in Phase 3 with a local stamped build, and in a review of the workflow diff.

---

## Phase 1: `system_info` module (status, build info, safe reader)

**Files:**
- Create: `robotframework_historic/system_info.py`
- Create: `tests/test_system_info.py`

**Interfaces (produced):**
- `UNKNOWN = "unknown"`
- `SupportEnd(NamedTuple)`: `date: datetime.date`, `source: str`
- `MYSQL_SUPPORT_END: dict[str, SupportEnd]`: `{"8.0": SupportEnd(date(2027, 1, 31), "Azure standard support"), "8.4": SupportEnd(date(2032, 4, 30), "MySQL community (Azure date not yet published)")}`
- `STARTED_AT: datetime.datetime`: aware UTC, set when the module is imported
- `months_before(d: date, months: int) -> date`: day clamped to the end of the target month
- `mysql_major(version: str | None) -> str | None`: `"8.0.39-azure"` → `"8.0"`; `None` or no match → `None`
- `support_end(version: str | None) -> SupportEnd | None`
- `mysql_support_status(version: str | None, today: date) -> str`: one of `"ok"`, `"yellow"`, `"red"`, `"unknown"`
- `package_version(name: str) -> str`: `importlib.metadata.version`, or `UNKNOWN` on `PackageNotFoundError`
- `build_info() -> dict`: keys `version` (`package_version("robotframework-historic")`), `commit` (7-character or `"dev"`), `commit_full` (str or `None`), `build_date` (aware UTC datetime or `None`), `started` (`STARTED_AT`). Reads `os.environ` `GIT_COMMIT` and `BUILD_DATE` each time it's called (not at import).
- `to_central(dt: datetime | None) -> datetime | None`: treats a naive datetime as UTC and converts to `US/Central` (pytz)
- `safe(fn: Callable[[], T]) -> T | str`: returns `fn()`, or logs a warning and returns `UNKNOWN` on any `Exception`

### Steps
- [x] Start the DB: `docker compose up -d db`
- [x] Write `tests/test_system_info.py` with these unit tests (no app fixtures):
  - `test_status_boundaries`, parametrized on `(today, expected)` with version `"8.0.39"` (support end 2027-01-31): `2026-01-30→"ok"`, `2026-01-31→"yellow"`, `2026-07-30→"yellow"`, `2026-07-31→"red"`, `2027-01-31→"red"`, `2027-02-01→"red"`.
  - `test_status_unknown`: `mysql_support_status(v, date(2026, 12, 30)) == "unknown"` for `v` in `"5.7.44"`, `None` and `"garbage"`.
  - `test_status_84_ok`: `mysql_support_status("8.4.3", date(2026, 12, 30)) == "ok"`.
  - `test_mysql_major_azure_suffix`: `mysql_major("8.0.39-azure") == "8.0"`.
  - `test_months_before_clamps`: `months_before(date(2026, 8, 31), 6) == date(2026, 2, 28)`.
  - `test_build_info_missing_stamp`: `monkeypatch.delenv("GIT_COMMIT", raising=False)`, same for `BUILD_DATE`. Assert `commit == "dev"`, `commit_full is None` and `build_date is None`.
  - `test_build_info_stamped`: set `GIT_COMMIT="0123456789abcdef0123456789abcdef01234567"` and `BUILD_DATE="2026-12-30T19:00:00Z"`. Assert `commit == "0123456"` and `build_date == datetime(2026, 12, 30, 19, 0, tzinfo=datetime.UTC)`.
  - `test_build_info_bad_date`: `BUILD_DATE="not-a-date"` → `build_date is None`.
  - `test_safe_returns_unknown`: `safe(lambda: 1 / 0) == "unknown"`, and `safe(lambda: 5) == 5`.
- [x] `docker compose --profile test run --rm tests pytest tests/test_system_info.py -v` → expect FAIL (`ModuleNotFoundError: No module named 'robotframework_historic.system_info'`).
- [x] Implement `system_info.py` to the interfaces above. Parse `BUILD_DATE` with `datetime.fromisoformat` (Python 3.14 accepts `Z`), and return `None` on `ValueError`.
- [x] Rerun the same command → expect all PASS.
- [x] `uvx ruff@0.17.8 check .; uvx ruff@0.17.8 format --check .` → both pass.
- [x] Commit: `feat(QE-7763): add system_info module with MySQL support status`

### Success Criteria
- [x] Every status, including the boundaries, and the missing and bad build stamp cases pass (AC3, AC5).

---

## Phase 2: Footer, `/system` route, template and access tests

**Files:**
- Modify: `robotframework_historic/app.py` (`index()`, new `system()` route, helper readers)
- Modify: `robotframework_historic/templates/index.html` (footer, Lead nav button)
- Create: `robotframework_historic/templates/system.html`
- Modify: `tests/test_access_control.py` (`GUARDED`, `test_lead_allowed_get`)
- Modify: `tests/test_system_info.py` (route tests)

**Interfaces:**
- Consumes: everything from Phase 1, imported as `from . import system_info`. Always call it as `system_info.<name>`, so tests can monkeypatch it.
- Produces in `app.py` (module-level functions, called by global name so tests can monkeypatch them):
  - `_mysql_version() -> str`: `SELECT VERSION()`
  - `_last_result() -> datetime | None`: `SELECT MAX(Last_Updated) FROM robothistoric.TB_PROJECT`
  - `_project_count() -> int`: `SELECT COUNT(*) FROM robothistoric.TB_PROJECT`
  - `_schema_sizes() -> list[tuple[str, int]]`: `SELECT TABLE_SCHEMA, SUM(DATA_LENGTH + INDEX_LENGTH) FROM information_schema.TABLES WHERE TABLE_SCHEMA = 'robothistoric' OR TABLE_SCHEMA IN (SELECT Project_Name FROM robothistoric.TB_PROJECT) GROUP BY TABLE_SCHEMA ORDER BY 2 DESC`
  - Each helper opens its own `mysql.connection.cursor()`. Every call site wraps it in `system_info.safe(...)`.
  - `index()` also passes `footer=dict(build=<build_info() with build_date and started converted via to_central>, maintenance_due=<status != "ok">)`. The status comes from `system_info.mysql_support_status(<safe(_mysql_version) or None if UNKNOWN>, datetime.date.today())`. The MySQL version and status are **not** passed to the template.
  - `@app.route("/system", methods=["GET"]) def system()`: the Lead guard first, then render `system.html` with:
    - `build`;
    - `mysql_version`, `mysql_status` and `mysql_support_end` (a `SupportEnd` or `None`);
    - `last_result` and `project_count`;
    - `total_size_mb` and `top_projects` (up to 5 `(name, size_mb)` pairs, excluding `robothistoric`). Sizes are in MB, rounded to 1 decimal. A failed size read sets both to `UNKNOWN`.
    - `python_version` (`platform.python_version()`), `flask_version` (`package_version("Flask")`) and `flask_mysqldb_version` (`package_version("flask-mysqldb")`).

### Steps
- [x] Add `("GET", "/system")` to `GUARDED`, and `"/system"` to the `test_lead_allowed_get` paths.
- [x] Add these route tests to `tests/test_system_info.py`, using the `client`, `viewer` and `lead` fixtures. Import `robotframework_historic.app as app_module` and `robotframework_historic.system_info as system_info`.
  - `test_footer_shown_unauthenticated`: `client.get("/")`, status 200; the body contains `b"running since"` and `b"build "`.
  - `test_footer_build_dev_without_stamp`: `monkeypatch.delenv("GIT_COMMIT", raising=False)` → the body contains `b"build dev"`.
  - `test_footer_hides_mysql_details`, parametrized over the unauthenticated client and the Viewer: the body has no `b"MySQL"` and no `b"8.0."` (the seeded server is `mysql:8.0`).
  - `test_footer_marker_when_due`: `monkeypatch.setattr(system_info, "mysql_support_status", lambda v, today: "red")` → the body contains `b"maintenance due"`. With `"ok"` → it doesn't.
  - `test_footer_marker_when_version_unreadable`: monkeypatch `app_module._mysql_version` to raise `MySQLdb.Error` → status 200, and `b"maintenance due"` is in the body.
  - `test_system_nav_link_lead_only`: the Lead home page contains `b'href="/system"'`; the unauthenticated and Viewer pages don't.
  - `test_system_page_lead`: the Lead `GET /system` is 200 and contains `b"MySQL"`, `b"8.0."`, `b"Flask"`, `b"flask-mysqldb"`, `b"Python"`, `b"rf_full_data"` and `b"Azure standard support"` (the 8.0 source).
  - `test_system_page_survives_unreadable_item`: monkeypatch `app_module._schema_sizes` to raise → the Lead `GET /system` is 200 and contains `b"unknown"`.
- [x] `docker compose --profile test run --rm tests pytest tests/test_system_info.py tests/test_access_control.py -v` → the new tests FAIL (404 or missing text).
- [x] Implement the helpers, the `index()` changes and the `system()` route in `app.py`.
- [x] `index.html`:
  - Add a Lead-only `<a class="btn btn-light text-primary" type=button href="/system"><i class="fa fa-info-circle"></i> <b>System Info</b></a>` inside the existing `{% if session.get('role') == 'lead' %}` block next to New Project.
  - Before `</body>`, add `<footer class="text-center text-muted small mt-4 mb-2">` that renders the footer line from Desired End State. Link the short SHA only when `commit_full` is set. Show a missing `build_date` as `unknown`. Show `{% if footer.maintenance_due %}<span class="badge badge-warning">maintenance due</span>{% endif %}`.
- [x] Create `system.html`: copy the `<head>` (Bootstrap and font-awesome links and styles) and the nav brand from `index.html`, plus a "Home" button to `/`. Render one Bootstrap table with sections for Build, MySQL, Data and Runtime. Colour the MySQL status badge: `ok` → `badge-success`, `yellow` → `badge-warning`, `red` → `badge-danger`, `unknown` → `badge-secondary`. Show the support end date with its source next to it, for example `Jan 31 2027 (Azure standard support)`, or `unknown`. Don't use `|safe`.
- [x] Rerun the same pytest command → all PASS.
- [x] Full suite: `docker compose --profile test run --rm tests` → all pass. Record the new total for Phase 4.
- [x] `uvx ruff@0.17.8 check .; uvx ruff@0.17.8 format --check .` → both pass.
- [x] Commit: `feat(QE-7763): add home footer, maintenance marker and Leads-only system info page`

### Success Criteria

#### Automated Verification
- [x] `/system` returns 403 for unauthenticated and Viewer sessions and 200 for Leads. The footer marker and hiding tests pass (AC2, AC3, AC4, AC5).

#### Manual Verification (unauthenticated first)
- [ ] `docker compose build rfhistoric; docker compose up -d`
- [ ] Unauthenticated: `(Invoke-WebRequest http://localhost:5001/).StatusCode` → `200`. In a browser, the footer shows `build dev`, a `running since` time in CST, and `maintenance due`, because local MySQL 8.0 is within 6 months of 2027-01-31 as of 2026-12-30. There is no MySQL text and no System Info button.
- [ ] Unauthenticated: `try { Invoke-WebRequest http://localhost:5001/system } catch { $_.Exception.Response.StatusCode.value__ }` → `403`.
- [ ] Viewer: log in as a Viewer user and repeat the two checks above → the same results (`403`, no MySQL text, no button).
- [ ] Lead: log in as a Lead user. The **System Info** button is visible, and `/system` → `200`. The page shows MySQL `8.0.x`, status red, support end Jan 31 2027 (Azure standard support), a last result time, project count `3`, a total size, top projects including `rf_full_data`, and the Python, Flask and flask-mysqldb versions.

---

## Phase 3: Build stamp (Dockerfile, publish workflow, PR smoke)

**Files:**
- Modify: `Dockerfile`
- Modify: `.github/workflows/build-and-publish.yml` ("Build Docker image" and "Summary" steps)
- Modify: `.github/workflows/pr-build.yml` (smoke `check` list)

### Steps
- [x] `Dockerfile`: after `RUN pip install .` (so the pip layer stays cached), add `ARG GIT_COMMIT=""`, `ARG BUILD_DATE=""` and `ENV GIT_COMMIT=${GIT_COMMIT} BUILD_DATE=${BUILD_DATE}`.
- [x] `build-and-publish.yml` "Build Docker image": add `--build-arg GIT_COMMIT=${{ github.sha }}` and `--build-arg BUILD_DATE=$(date -u +%Y-%m-%dT%H:%M:%SZ)` to `docker build`. Add a `**Commit:** ${{ github.sha }}` line to the Summary step. For both triggers (push to master and merged PR), `github.sha` is the master commit.
- [x] `pr-build.yml` smoke: add `check /system 403`.
- [x] Commit: `build(QE-7763): stamp commit and build date into the image`

### Validation
- [x] Unstamped: `docker compose build rfhistoric; docker compose up -d`. The home page footer shows `build dev`.
- [x] Stamped: `docker compose build --build-arg GIT_COMMIT=$(git rev-parse HEAD) --build-arg BUILD_DATE=$((Get-Date).ToUniversalTime().ToString('yyyy-MM-ddTHH:mm:ssZ')) rfhistoric; docker compose up -d rfhistoric`. The footer shows `build <first 7 of HEAD>`, linked to the GitHub commit, and a `built` time in Central (AC1).
- [x] `docker compose exec rfhistoric printenv GIT_COMMIT` → the full SHA.
- [x] Tear down: `docker compose --profile test down -v`. `docker compose ps -a` is empty.

### Success Criteria
- [x] Stamped and unstamped builds both render correctly. The workflow diff passes both build args (AC1).

---

## Phase 4: Docs and version bump

**Files:**
- Modify: `README.md`
- Modify: `version.py`

### Steps
- [x] `version.py`: `VERSION = "0.4.0"`.
- [x] `README.md`: add a `## System info and MySQL support dates` section after "Release and rollback" (line 110). It covers:
  - the footer contents and what `build dev` means;
  - the Leads-only `/system` page;
  - the status rules (OK above 12 months; yellow at 12 months or less; red at 6 months or less or past; unknown when not listed);
  - **how to add a support date:** add a `"<major>.<minor>": SupportEnd(date(YYYY, M, D), "<source>")` entry to `MYSQL_SUPPORT_END` in `robotframework_historic/system_info.py`. Use Azure's published date when it exists. Otherwise, use the MySQL community date with the source `"MySQL community (Azure date not yet published)"`. Add a status test, and bump the version.
  - **Replacing a provisional date:** when Azure publishes a date for a version that uses a community date (8.4 today), replace both the date and the source, update its tests, and bump the version.
- [x] `README.md` "Running tests" step 2: update `66 passed` to the actual total from the Phase 2 full run.
- [x] Commit: `docs(QE-7763): document system info and MySQL support dates; bump to 0.4.0`

### Success Criteria
- [x] The README explains how to add a MySQL support date (AC6), and the expected test count matches the actual run.

---

## Phase 5: Pre-PR review, bookkeeping and draft PR

- [x] Run VS Code "Review changes" or CLI `/review` on the branch diff against `master`. Start the prompt with: "Read every `.github/instructions/*.instructions.md` file that matches the changed files, and apply its Flag/Accept rules." Fix each finding, or record why it was dismissed for the PR description.
- [x] Final run: `docker compose up -d db; docker compose --profile test run --rm tests` → all pass. Then `uvx ruff@0.17.8 check .; uvx ruff@0.17.8 format --check .` → both pass. Tear down with `docker compose --profile test down -v`.
- [x] Bookkeeping: tick every checkbox in this plan (including this one), and set `status: complete` in this plan's and the research doc's front matter. Then `git mv` both into `archive/` subfolders (`.context/domains/observability/plans/archive/` and `.context/domains/observability/research/archive/`), and update the `research:` path in this plan. Commit: `docs(QE-7763): archive completed plan and research`.
- [x] Push: `gh auth switch -u neiljhowell`, `git push -u origin QE-7763`.
- [x] Still as `neiljhowell`, open a **draft** PR with `gh pr create --draft --base master --title "QE-7763: Show running version and system info, with MySQL support alert"` and a body that follows `.github/pull_request_template.md`. Set `Jira: QE-7763`, give a summary of the changes, list the exact pytest and ruff commands with their results, and add any dismissed review findings. Tick the Copilot review checkbox. Then run `gh auth switch -u Neil-Howell_fortive`.
- [x] Confirm `lint`, `build-and-smoke`, `analyze (python)` and `analyze (actions)` pass on the PR.

### Success Criteria
- [x] The draft PR is open and its checks pass.

---

## Acceptance Criteria Map
| AC | Covered by |
|---|---|
| 1. Deployed footer shows the master commit; local shows "build dev" | Phase 1 `test_build_info_*`, Phase 2 `test_footer_build_dev_without_stamp`, Phase 3 stamped build and workflow args |
| 2. 403 for unauthenticated and Viewer, no MySQL details; Lead sees the page and nav link | Phase 2 `GUARDED`, `test_footer_hides_mysql_details`, `test_system_nav_link_lead_only`, `test_system_page_lead`, manual checks |
| 3. OK/yellow/red/unknown thresholds; marker on yellow, red and unknown | Phase 1 `test_status_*`, Phase 2 `test_footer_marker_*` |
| 4. An unreadable item shows "unknown" and the page loads | Phase 1 `test_safe_returns_unknown`, Phase 2 `test_system_page_survives_unreadable_item` |
| 5. Tests cover access, statuses and boundaries, and a missing stamp | Phases 1–2 |
| 6. README explains adding a MySQL support date | Phase 4 |

## Risks
- **Production already runs MySQL 8.4** (confirmed 2026-12-30), so production should show status `ok` and no marker. Local compose still runs 8.0, so local runs show `red` and the marker.
- **`information_schema.TABLES` sizes are InnoDB estimates**, and the query may be slow on a large server. It's Lead-only and wrapped in `safe()`.
- **The tests image's package metadata version** is set when the image is built, so the tests don't assert an exact version.
- **Azure may publish an 8.4 date earlier than 2032-04-30**, which would mean a late warning. The `/system` page labels the date as provisional, and the README explains how to replace it.
- **Release ordering:** if another PR also bumps `version.py`, coordinate so each release gets a unique version.

## External Dependencies
- Docker and docker compose (seeded `mysql:8.0`), `uvx` for ruff `0.17.8`, and `gh` with the `neiljhowell` account for push and PR.
- GitHub Actions (`pr-build.yml`, `codeql.yml`, `build-and-publish.yml`). ProGet publishing happens after merge, outside this plan.

## References
- Jira QE-7763
- Research: `.context/domains/observability/research/2026-12-30-version-system-info.md`
- Prior plan format: `.context/domains/dependency-management/plans/archive/2026-12-28-flask-mysqldb-3-upgrade.md`
