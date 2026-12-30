---
date: 2026-12-30
author: Neil Howell
domain: observability
jira: QE-7763
scope: "robotframework_historic/app.py, robotframework_historic/templates/index.html, version.py, setup.py, Dockerfile, docker-compose.yml, .github/workflows/build-and-publish.yml, .github/workflows/pr-build.yml, tests/, README.md, docs/RELEASE.md"
status: complete
---

# Research: Running Version, System Info Page and MySQL Support Alert
## Jira: QE-7763 — RF Historic | Show running version and system info, with MySQL support alert

### Research Question
What do we need to know to fix QE-7763: show the running version and build stamp in the home page footer, add a Leads-only System info page, and warn before the MySQL major version loses support?

### Summary
The app has no version display, no build stamp, and no system info route. The only version source is `version.py` (`VERSION = "0.3.4"`), read by `setup.py` and by the publish workflow to tag the image. The image is built with a plain `docker build .` and no build args, so no commit or build date reaches the container. The home page (`index.html`) has a nav bar with Lead-only buttons but no page footer (only per-card `card-footer` divs). All routes live in `app.py`; Lead routes use `if session.get("role") != "lead": return "Forbidden", 403`. MySQL is reached through flask-mysqldb 3.0 with `init_app` deferred to `main()` and the pytest fixture. Projects are rows in `robothistoric.TB_PROJECT` (with `Last_Updated`), and each project is its own database. Tests run in a `tests` compose service against seeded MySQL 8.0 and already parametrize guarded routes for unauthenticated, Viewer and Lead.

---

### Detailed Findings

#### 1. Ticket Scope and Acceptance Criteria (Jira)
- Status: Develop, assignee Neil Howell.
- Scope: footer for everyone (version, commit, build date, running since); plain "maintenance due" marker when MySQL needs attention, with no MySQL details for non-Leads; Leads-only System info page (build details, MySQL version and support status, last result received, project count, database size, five largest projects, Python/Flask/flask-mysqldb versions); MySQL support dates stored in the repo (8.0 = 2027-01-31, 8.4 = 2032-04-30); image build stamps the master commit and build date.
- Out of scope: CPU/memory/pod health, MySQL minor version alerts, notifications, session logout on restart.
- AC: deployed footer shows the master commit, unstamped local builds show "build dev"; unauthenticated and Viewer get 403 on System info and see no MySQL details; Leads see the page and a nav link; status OK above 12 months, yellow at 12 months or less, red at 6 months or less or past, unknown when unlisted; yellow/red/unknown show the footer marker; an unreadable item shows "unknown" and the page still loads; automated tests cover access, each status including boundaries, and a missing build stamp; README explains adding a MySQL support date.

#### 2. Version Source and Packaging
- `version.py:3` — `VERSION = "0.3.4"`. The only version source.
- `setup.py:2,13` — `import version`; `version=version.VERSION`. `setup.py:28` `include_package_data=True`; `setup.py:31` `install_requires=REQUIREMENTS` (from `requirements.txt`).
- `setup.py:32-33` — `console_scripts` entry point `rfhistoric` → `app.main`.
- `MANIFEST.in` — `recursive-include robotframework_historic/templates *`. No other package data.
- `version.py` is at the repo root, outside the `robotframework_historic` package.
- `docs/RELEASE.md:9-10` — the version changes only when `version.py` is bumped; every master merge publishes `:latest` and `:<VERSION>`.

#### 3. Image Build and Publish
- `Dockerfile` — `FROM python:3.14`, `COPY . /app`, `RUN pip install .`, `CMD rfhistoric -s ... -a "${FLASKHOST}"`. No `ARG`/`ENV` for commit or date. There is no `.dockerignore`, so `.git` is in the build context.
- `.github/workflows/build-and-publish.yml:33-37` — reads `VERSION` with Python; `:47-52` runs `docker build -t ...:latest -t ...:<VERSION> .` with no `--build-arg`. Triggers: push to master, merged PR closed, workflow_dispatch.
- `.github/workflows/pr-build.yml` — `lint` (ruff 0.17.8); `build-and-smoke` (`docker compose build rfhistoric`, curl `/` with retries, status checks on several routes, then `docker compose --profile test run --rm tests`).
- `docker-compose.yml` — `rfhistoric` uses `build: .` with no build args (local builds are unstamped). `db` is `mysql:8.0` with a latin1 server charset.

#### 4. App Structure (`robotframework_historic/app.py`)
- `app.py:1-10` — imports `Flask, render_template, request, redirect, url_for, session`; `MySQL, MySQLdb` from `flask_mysqldb`; `bcrypt`, `secrets`, `string`, `pytz`, `datetime`, `logging`, `time`.
- `app.py:12-15` — module-level `app`, `mysql = MySQL()` (no app), `CENTRAL = pytz.timezone("US/Central")`. No process start time is recorded.
- `app.py:18-25` — `index()` runs `select * from TB_PROJECT ORDER BY Project_Name ASC` in `robothistoric`, applies `convert_utc_to_cst`, and renders `index.html` with `data` only.
- Lead guards: `app.py:35,42,88,118,287,294` — `if session.get("role") != "lead": return "Forbidden", 403`.
- `app.py:356` — `except MySQLdb.Error` (existing error-handling pattern).
- `app.py:560-561` — `use_db()` runs `USE <db>`.
- `app.py:574-588` — `convert_utc_to_cst()` converts naive UTC datetimes to US/Central.
- `app.py:591-610` — `main()` sets `MYSQL_HOST/PORT/USER/PASSWORD`, `MYSQL_DB="robothistoric"`, `MYSQL_CHARSET="utf8"`, `auth_plugin`; calls `mysql.init_app(app)`; sets a random `secret_key`; runs `app.run(host=args.apphost)`.
- There is no `context_processor`, no `before_request`, and no `/system` or `/version` route.

#### 5. Templates
- Each template is standalone HTML (no base template or `extends`).
- `index.html:45-62` — nav bar: Logout, Lead-only **New User** (`:55-56`), Login (`:59`), Lead-only **New Project** (`:61-62`), guarded with `{% if session.get('role') == 'lead' %}`.
- `index.html:74-99` — project cards: `item[1]` name, `item[2]` pipeline link, `item[3]` image, `item[5]` last updated (`strftime('%b %d %Y %I:%M %p %Z')`), `item[6]` total executions, `item[7]` recent pass %; `card-footer` at `:95` with Lead-only Delete (`:96-97`).
- `index.html:106` — `</body>`. There is no page-level footer.
- Other `footer` matches are card footers: `eidtmetrics.html:116`, `failures.html:110`, `tmetrics.html:129`.

#### 6. Data Available for System Info
- `docker/init.sql:12-13` — `robothistoric` and `accounts` databases. `:31-37` — `TB_PROJECT` (`Project_Id`, `Project_Name`, `Project_Desc`, `Project_Image`, `Created_Date`, `Last_Updated`, `Total_Executions`, `Recent_Pass_Perc`, `Overall_Pass_Perc`).
- `:52` and `:151` — each project is its own database (`rf_full_data`, `roomba_sync_data`) with `TB_EXECUTION`, `TB_SUITE`, `TB_TEST`, `TB_DELETION_LOG`.
- Tests already query `information_schema.SCHEMATA` (`tests/test_access_control.py:22-24`). No app code reads `information_schema` or runs `SELECT VERSION()`.

#### 7. Tests
- `tests/conftest.py:52-57` — `login_as(client, role)` sets `session["role"]` directly.
- `tests/conftest.py:60-77` — session-scoped `app_config` imports `app, mysql`, updates config, calls `mysql.init_app(app)`.
- `tests/conftest.py:80-92` — `client`, `viewer`, `lead` fixtures.
- `tests/test_access_control.py:7-16` — `GUARDED` list; `:38-45` parametrized 403 tests for unauthenticated and Viewer; `:48-53` Lead allowed GETs; `:99` public routes with no session.
- Other files: `test_delete_flow.py`, `test_schema.py`, `test_smoke.py`.
- `tests/Dockerfile` — `pip install . -r requirements-test.txt`, `CMD ["pytest"]`. `requirements-test.txt` — `pytest~=9.2`. `pytest.ini` — `testpaths = tests`, `pythonpath = .`.

#### 8. Docs
- `README.md:110-114` — "Release and rollback" links to `docs/RELEASE.md`. `README.md:116` "Running tests", `:145` "Lint". No section on MySQL support dates.

---

### Code References
- `version.py:3` — `VERSION = "0.3.4"`
- `setup.py:13,28,31-33` — version, package data, requirements, console script
- `MANIFEST.in:1` — templates included in the package
- `Dockerfile:10-12,18` — copy, install, CMD; no build args
- `.github/workflows/build-and-publish.yml:33-37,47-52` — version read and image build
- `.github/workflows/pr-build.yml` — lint, build-and-smoke, pytest
- `docker-compose.yml` — `db` mysql:8.0, `rfhistoric` local build, `tests` profile
- `robotframework_historic/app.py:12-15` — `app`, `mysql`, `CENTRAL`
- `robotframework_historic/app.py:18-25` — `index()`
- `robotframework_historic/app.py:35,42,88,118,287,294` — Lead guards
- `robotframework_historic/app.py:560-561` — `use_db()`
- `robotframework_historic/app.py:591-610` — `main()`
- `robotframework_historic/templates/index.html:45-62,95-99,106` — nav, card footer, end of body
- `docker/init.sql:12-13,31-37,52,151` — databases and `TB_PROJECT`
- `tests/conftest.py:52-92` — login helper and fixtures
- `tests/test_access_control.py:7-16,38-53,99` — guarded routes and access tests
- `README.md:110-145` — release, tests, lint sections
- `docs/RELEASE.md:9-10` — release and version bump process

### Architecture Patterns
- One module, `app.py`, holds all routes; templates are standalone with no shared layout.
- Route guard `session.get("role") != "lead"` → `"Forbidden", 403`; template guard `{% if session.get('role') == 'lead' %}`.
- Config comes from CLI args in `main()`; the extension is initialized late with `init_app`.
- Each request runs `USE <db>`; projects are separate databases listed in `robothistoric.TB_PROJECT`.
- Datetimes are stored as UTC and shown in US/Central.
- Tests run in Docker against seeded MySQL; access tests are parametrized by role.

### Constraints Discovered
- Path rules in `.github/instructions/` apply: Lead route guards, SQL parameterization (identifiers allow-listed), Jinja autoescape.
- No `.dockerignore`; `.git` is in the build context, but the image has no git stamp.
- The publish workflow builds with no build args; local compose builds are unstamped (AC expects "build dev").
- `version.py` is outside the package, so installed code cannot `import version` without a path change.
- Templates do not share a layout, so a footer or nav link is added per template.
- The footer must show no MySQL details to non-Leads.
- Pre-PR Copilot review is required for changes to `robotframework_historic/`, `scripts/` and `.github/workflows/`.
- ruff 0.17.8 lint and format are enforced in CI.

### Potential Approaches
- Build stamp: `ARG`/`ENV` for commit and build date in `Dockerfile`, passed with `--build-arg` from `build-and-publish.yml` (`github.sha`, a date); empty means "dev".
- Version at runtime: `importlib.metadata.version("robotframework-historic")`, or copy `VERSION` into the package.
- Running since: record a timestamp at import or in `main()`.
- Footer data: a Flask `context_processor`, or values passed from `index()`.
- MySQL support dates: a dict or data file in the package keyed by major version (`"8.0"`, `"8.4"`); status from `SELECT VERSION()` compared with the date.
- System info queries: `information_schema.TABLES` for database sizes; `TB_PROJECT` count and `MAX(Last_Updated)`; each wrapped so a failure gives "unknown".
- Library versions: `sys.version`, `importlib.metadata.version(...)`.

### Answered Questions
- **Does `importlib.metadata` work in the installed image?** Yes. `setup.py:12` sets `name="robotframework-historic"`. In the local `qe-7758-rfhistoric` image, `importlib.metadata.version(...)` returned `0.3.3` for `robotframework-historic`, `3.1.3` for `Flask`, and `3.0.0` for `flask-mysqldb`. (That image was built before the 0.3.4 bump.) `pip install .` writes this metadata, so the version comes from `version.py` at build time.
- **Where does "last result received" come from?** `TB_PROJECT.Last_Updated`. The parser (`robotframework-historic-parser==0.1.4`, `README.md:88-90`) runs `UPDATE tb_project SET Last_Updated = now(), Total_Executions = ..., Recent_Pass_Perc = ...` after each upload (`rfhistoricparser.py:143-144`). So `MAX(Last_Updated)` in `robothistoric.TB_PROJECT` is the newest result, and no scan of the project databases is needed. `now()` is MySQL server time. The app treats it as UTC (`convert_utc_to_cst`).
- **Which time zone should the footer use?** US/Central. Every datetime the app shows goes through `convert_utc_to_cst` (`app.py:574-588`), and `index.html:79` formats with `%b %d %Y %I:%M %p %Z`. Using the same helper and format keeps the footer consistent.
- **Where should the nav link go?** On `index.html` only. That is the only template with a nav bar that has Login or Lead buttons (`/register`, `/login` and `/newdb` links appear only at `index.html:56,59,62`). The footer AC also says "home page".
- **Does the AKS deployment provide another stamp source?** Not that the repo shows. `docs/RELEASE.md:3` documents a deployment that tracks `:latest` with `imagePullPolicy: Always`. The repo has no k8s manifests; the only YAML outside `.github/` is `docker-compose.yml`. The image is the only source the repo controls.
- **How can the status tests be deterministic?** The repo has no time-freezing library (`requirements-test.txt` contains only `pytest~=9.2`). Two options exist without new dependencies: pytest's built-in `monkeypatch`, or a status function that takes a `today` argument.

- **Which time zone should the build date use?** Store it in UTC as ISO 8601 (`date -u +%Y-%m-%dT%H:%M:%SZ` on the `ubuntu-latest` runner, passed as a build arg). Store "running since" in UTC too. Show both in US/Central using `convert_utc_to_cst` and the `index.html:79` format, matching how the app stores (UTC) and shows (Central) other datetimes.

### Open Questions
- None.
