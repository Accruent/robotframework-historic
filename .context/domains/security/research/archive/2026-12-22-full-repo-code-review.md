---
date: 2026-12-22
author: Neil Howell
domain: security
jira: QE-7727
related: QE-7716
scope: "robotframework_historic/app.py, robotframework_historic/args.py, robotframework_historic/templates/*.html, scripts/*.py, tests/*.py, docker-compose.yml, Dockerfile, pyproject.toml, .context/**/*.md, docs/RELEASE.md"
status: complete
---

# Research: RF Historic Full-Repo Code Quality and Security Review
## Jira: QE-7727 — robotframework-historic: Full-repo code quality and security review

### Research Question
What do we need to know to fix QE-7727? Specifically: what code is in scope, where untrusted input reaches SQL and templates, how routes are guarded, and where duplication and dead code exist.

### Summary
The ticket asks for a one-time baseline review of all Python, templates and scripts, because PR reviews only see diffs. The deliverable is a findings list on the ticket, rated by severity, with a follow-up ticket for each medium-or-higher finding. The ticket allows no code changes. All 20 routes live in `robotframework_historic/app.py`. Six Lead-only routes use the `session.get("role") != "lead"` guard. Every `/<db>/...` route passes the URL `db` segment to `use_db()`, which formats it into `USE %s;` with no allow-list. Fourteen `cursor.execute` calls build SQL with `%` or `.format()` from request values (`eid`, `textField`, `rowField`, `search`, `eid_one`/`eid_two`, `db_name`, `db_desc`, `db_image`). Each carries a ruff `noqa: S608/UP031` with the comment "parameterization out of scope for lint-only change". No template uses `|safe`, `Markup` or `autoescape false`. Comment-write POST routes have no role guard. The scripts use backtick-quoted or `quote_ident` identifiers. The review runs alongside the planned MySQL 5.7 → 8.0 → 8.4 upgrade (QE-7716). Several findings touch the same lines that the upgrade depends on: the unused `auth_plugin` key, `charset="utf8"`, the dashboard aggregates that rely on `ONLY_FULL_GROUP_BY` being off, the `mysql:5.7` compose pin with `NO_AUTO_CREATE_USER`, and identifiers that are formatted into SQL without quoting (section 9).

---

### Detailed Findings

#### 1. Ticket Context (from Jira)
- Status: Develop.
- Scope: review all Python, templates and scripts for security (SQL injection, XSS, auth guards), simplification, duplication and dead code. Do it after the scanning ticket (CodeQL, QE-7725 era) and the lint ticket (ruff, `.context/domains/code-quality/`) land.
- Acceptance criteria: findings are documented on the ticket. Each medium+ finding has a follow-up ticket. No code changes in this ticket.

#### 2. Review Surface (tracked files, excluding `.context/` and static assets)
- `robotframework_historic/app.py` — all routes and helpers (`use_db`, `sort_tests`, `convert_utc_to_cst`, `main`).
- `robotframework_historic/args.py` — CLI options with defaults (`superuser` / `passw0rd`, host `0.0.0.0`).
- `robotframework_historic/templates/` — 17 templates.
- `scripts/` — `migrate_qe7360.py`, `rollback_qe7360.py`, `migrate_qe7617.py`, `rollback_qe7617.py`.
- `tests/` — `test_access_control.py`, `test_delete_flow.py`, `test_schema.py`, `test_smoke.py` (pytest against Docker Compose).
- Review rules already in the repo: `.github/instructions/sql-parameterization.instructions.md`, `lead-route-guards.instructions.md`, `jinja-autoescape.instructions.md`.

#### 3. Route Inventory and Guards (`app.py`)
| Route | Line | Methods | Guard |
|---|---|---|---|
| `/` | 18 | GET | none |
| `/redirect` | 28 | GET | none |
| `/<db>/deldbconf` | 33 | GET | lead |
| `/<db>/delete` | 40 | GET | lead |
| `/login` | 52 | GET, POST | none |
| `/logout` | 80 | GET, POST | none |
| `/register` | 86 | GET, POST | lead |
| `/newdb` | 116 | GET, POST | lead |
| `/<db>/dashboard` | 187 | GET | none |
| `/<db>/ehistoric` | 259 | GET | none |
| `/<db>/deleted` | 269 | GET | none |
| `/<db>/deleconf/<eid>` | 285 | GET | lead |
| `/<db>/edelete/<eid>` | 292 | GET | lead |
| `/<db>/tmetrics` | 380 | GET, POST (writes `Test_Comment`) | none |
| `/<db>/metrics/<eid>` | 406 | GET | none |
| `/<db>/tmetrics/<eid>` | 434 | GET, POST (writes `Test_Comment`) | none |
| `/<db>/failures/<eid>` | 453 | GET, POST (writes `Test_Comment`) | none |
| `/<db>/search` | 474 | GET, POST | none |
| `/<db>/flaky` | 491 | GET | none |
| `/<db>/compare` | 531 | GET, POST | none |

- Destructive actions (`/delete`, `/edelete/<eid>`) run on GET. The confirm pages link to them with plain `<a href>` (`deldbconf.html:72`, `deleconf.html:79`).
- No CSRF token handling exists. There is no Flask-WTF and no token field in any `<form>`.
- `register()` reads `role` from the form, defaulting to `viewer` (`app.py:96`). After insert it sets `session["name"]` and `session["email"]` to the new user's values while keeping the Lead's `role` (`app.py:111-112`).

#### 4. SQL Construction
- `use_db()` (`app.py:560-561`) runs `"USE %s;" % db_name`. It is called with the raw URL `db` segment by every `/<db>/...` route, and with `db_name` from the `/newdb` form.
- String-formatted SQL with request-derived values:
  - `app.py:45` `DROP DATABASE %s` and `app.py:47` `DELETE ... Project_Name='%s'` (`db` from URL; Lead-only).
  - `app.py:128` `Create DATABASE %s` and `app.py:131-135` `INSERT INTO TB_PROJECT ... '%s','%s','%s'` (form `dbname`, `dbdesc`, `dbimage`; Lead-only).
  - `app.py:387-389`, `441-443`, `460-462` `Update TB_TEST SET Test_Comment='%s' WHERE Test_Id=%s` (form `textField`, `rowField`; unguarded).
  - `app.py:411`, `414`, `423`, `448`, `468` `... WHERE Execution_Id=%s` (URL `eid`; unguarded).
  - `app.py:417-419` `Project_Name='%s'` (`db` from URL).
  - `app.py:481` `LIKE '%{name}%'` via `.format(name=search)` (form `search`; unguarded).
  - `app.py:539-547` `Execution_Id=%s` (form `eid_one`, `eid_two`; unguarded).
  - `app.py:401` and `503-505` format DB-sourced values (`data`, `last_five[0][0]`).
- Parameterized queries already exist in `login()` (`app.py:58`), `register()` (`app.py:99-109`) and `delete_eid()` (`app.py:300-370`). They show the `cursor.execute(sql, params)` pattern used by `flask_mysqldb`.
- Each formatted call carries `# noqa: S608, UP031` (or `UP032`) from the ruff lint ticket. Ruff `select` includes `S` (`pyproject.toml:7`).
- Scripts: `migrate_qe7360.py:102` and `rollback_qe7360.py:69` use `` "USE `%s`" % project `` with names read from `TB_PROJECT`. `migrate_qe7617.py:106` uses `quote_ident()`. `rollback_qe7617.py:40` formats `db.table DROP INDEX name` from constants and the project list.

#### 5. Templates (Jinja autoescape)
- Flask autoescapes `.html` templates. No `|safe`, `Markup`, `render_template_string` or `{% autoescape false %}` exists.
- Values inside `<script>` blocks: `dashboard.html:338`, `368` emit `{{item[0]}}`..`{{item[3]}}` (numeric DB columns) as bare JS literals.
- `index.html:97` puts `{{item[1]}}` (project name) in an `href`. `ehistoric.html:106` puts `{{item[0]}}` (execution id) in hrefs.
- `Test_Comment` (`item[6]`) renders inside `<textarea>` in `tmetrics.html:120`, `eidtmetrics.html:107`, `failures.html:101`.
- Lead-only UI controls: `index.html:55-62`, `96-97`, `ehistoric.html:106`, `register.html:57`, `deleconf.html:58`.

#### 6. Auth and Session
- `login()` (`app.py:53-77`) calls `fetchone()` then `len(user) > 0` (`app.py:64`). `fetchone()` returns `None` for an unknown email.
- Password check: `bcrypt.hashpw(password, stored) == stored` (`app.py:65-67`).
- `main()` (`app.py:591-607`) sets `app.secret_key` to a random 12-character string on each start (`app.py:602-605`).
- `args.py` defaults DB credentials to `superuser` / `passw0rd`. `docker-compose.yml:13`, `16`, `29`, `44`, `60` use `password`. `Dockerfile:18` passes `-p "${PASSWORD}"` on the command line.

#### 7. Duplication and Dead Code
- The comment-update POST block is repeated three times (`app.py:383-391`, `437-445`, `456-464`).
- Each template repeats the full `<head>`, CDN includes and nav tab list. For example, the "Deleted Runs" tab is in `compare.html:117`, `dashboard.html:109`, `flaky.html:63`, `search.html:96`, `tmetrics.html:63`, `ehistoric.html:64`, `deletedhistoric.html:62`. There is no `{% extends %}` base layout.
- `flaky()` computes `one`..`five` by hand (`app.py:507-511`) and has commented-out `print` lines (`app.py:514-518`).
- Commented code: `app.py:46` (`# use_db(...)`), `app.py:598-599` (`MYSQL_CURSORCLASS`).
- `add_db()` swallows exceptions with `print(str(e))` (`app.py:180-181`). `delete_eid()` uses `app.logger.exception`.
- `dashboard()` runs three aggregate queries with `order by` but no `LIMIT` (`app.py:220-237`).

#### 8. Existing Test Coverage (`tests/`)
- `test_access_control.py` — the `GUARDED` list is parametrized for unauthenticated and viewer 403s. It also covers Lead GETs, Lead project delete, Lead register, login and logout.
- `test_delete_flow.py` — execution delete audit, rollback and auth.
- `test_schema.py` — `/newdb` indexes and the migration scripts.
- `test_smoke.py` — 200s for the index, project pages and execution pages.
- No tests cover the comment-write POSTs, `/search` POST, `/compare` POST or injection inputs.

#### 9. Overlap with the MySQL 8.0 / 8.4 Upgrade (QE-7716)
Source: `.context/domains/dependency-management/research/archive/2026-12-08-mysql-57-to-80-upgrade.md`. Line numbers there predate later edits; the current lines are below.
| Item | Current location | 8.0 effect | 8.4 effect |
|---|---|---|---|
| Compose pin and sql-mode | `docker-compose.yml:6-7` (`mysql:5.7`, `NO_AUTO_CREATE_USER`) | The `NO_AUTO_CREATE_USER` mode was removed in 8.0, so the server rejects this `--sql-mode` value. | Same. |
| Aggregate queries without `GROUP BY` | `app.py:225`, `230`, `235` (`dashboard()`) | Fails with error 1140 if `sql_mode` gains `ONLY_FULL_GROUP_BY` (the 8.0 default). | Same. |
| Unused auth config | `app.py:601`, `tests/conftest.py:72` (`app.config["auth_plugin"]`) | Has no effect: `flask_mysqldb` reads only `MYSQL_*` keys. | `mysql_native_password` is off by default, so accounts move to `caching_sha2_password`. |
| Client charset | `scripts/migrate_qe7360.py:57`, `rollback_qe7360.py:39`, `migrate_qe7617.py:49`; `flask_mysqldb` default `MYSQL_CHARSET="utf8"` | `utf8` becomes a deprecated alias for `utf8mb3`. The server default becomes `utf8mb4`. | Same. |
| DDL with no engine or charset | `app.py:139-177` (`/newdb` CREATE TABLEs), `docker/init.sql` | New projects pick up the server defaults (utf8mb4 on 8.0), while existing data stays latin1. | Same. |
| Unquoted identifiers | `use_db` `app.py:561`, `app.py:45`, `128`; `rollback_qe7617.py:40`, `migrate_qe7617.py:105` | Project names that clash with 8.0's new reserved words (e.g. `RANK`, `GROUPS`, `SYSTEM`) fail without backticks. `migrate_qe7360.py:102` and `rollback_qe7360.py:69` already use backticks, and `migrate_qe7617.py:106` uses `quote_ident`. | Same. |
| Formatted values in SQL | section 4 list | No version-specific change. Parameterized queries pass values to the server separately from the SQL text, so they behave the same on every version. | Same. |
| Error swallowing | `app.py:180-181` (`print(str(e))` in `/newdb`) | 8.0 DDL/charset/auth errors here are only printed to stdout. | Same. |
| Test matrix | `docker-compose.yml`, `tests/` | QE-7716 ran the pytest suite against 8.0.46 and 8.4.13 locally (64 passed, 2 xfailed). CI runs on 5.7 only. | Same. |
- Out-of-repo dependencies from QE-7716 (not code-reviewable here): the publisher's `mysql-connector` 2.2.9 requires `mysql_native_password`, which blocks 8.4. Azure `sql_mode` and charset carry-over need checking after the upgrade. 8.0 standard support ends 2027-01-31.
- Upgrade tickets already exist: **QE-7718** [Ready] 5.7 → 8.0 in place (compose to `mysql:8.0`, drop `NO_AUTO_CREATE_USER`), and **QE-7719** [Ready] 8.0 → 8.4 plus publisher driver replacement (depends on QE-7718).

#### 10. External Evidence (gathered 2026-12-22)
- **Prerequisite tickets:** QE-7724 (secret scanning + CodeQL), QE-7725 (ruff lint + CI) and QE-7726 (Copilot review) are all Done.
- **Existing follow-up:** **QE-7729** [Ready] "Parameterize dynamic SQL in RFHistoric app.py" already covers section 4. Its scope: DB-API params for values, an allow-list for `db` identifiers, and removing every `noqa: S608` marker. New follow-ups should not duplicate it.
- **CodeQL** (`gh api .../code-scanning`, as `neiljhowell`; `Neil-Howell_fortive` gets 403): the latest `master` analyses (2026-12-22) for `/language:python` (43 rules) and `/language:actions` (17 rules) report `results=0`. There are 0 open and 0 dismissed alerts. CodeQL does not flag the formatted SQL in section 4.
- **Python dependencies** (`uvx pip-audit -r requirements.txt`): "No known vulnerabilities found". Pins: `Flask~=3.1.3`, `bcrypt~=5.1.0`, `flask-mysqldb~=2.0.0`, `pytz~=2026.6`, `setuptools~=84.2`.
- **CDN front-end libraries** (OSV.dev npm query). All are loaded from public CDNs with no `integrity`/SRI attribute:
  | Library | Version | Templates | Known CVEs |
  |---|---|---|---|
  | jQuery | 1.11.1 | `index.html:12` | CVE-2015-9251, CVE-2019-11358, CVE-2020-11023 |
  | jQuery | 3.2.1 | `login`, `register`, `newdb`, `deldbconf`, `deleconf` | CVE-2019-11358, CVE-2020-11022, CVE-2020-11023 |
  | jQuery | 3.3.1 | `metrics.html:13` | CVE-2019-11358, CVE-2020-11022, CVE-2020-11023 |
  | jQuery | 3.4.1 | 9 data-table templates | CVE-2020-11022, CVE-2020-11023 |
  | Bootstrap | 3.4.1 | 9 data-table templates | CVE-2024-6485, CVE-2025-1647 |
  | Bootstrap | 4.1.1 | `index`, `login`, `register`, `newdb`, `deldbconf`, `deleconf`, `redirect` | CVE-2018-14040/14041/14042, CVE-2019-8331 |
  | Bootstrap | 4.1.3 | `metrics.html:11` | CVE-2019-8331 |
  | DataTables | 1.10.19 | data-table templates + `metrics` | CVE-2020-28458, CVE-2021-23445 |
  | JSZip | 3.1.3 | data-table templates + `metrics` | CVE-2021-23413, CVE-2022-48285 |
  | DataTables Buttons | 1.5.2 / 1.6.1 | data-table templates + `metrics` | none listed |
  Font Awesome 4.7.0 and Google Charts `loader.js` were not queried. Font Awesome is CSS only, and the Charts loader is unversioned.
- **Deployment** (`kubectl`, read-only): `rfhistoric-depl` runs 1 replica of `rfhistoric:latest`. `main()` serves it with Flask's built-in `app.run` server. The nginx ingress has no `tls` block and sets `ssl-redirect: "false"`. Logins and session cookies travel over plain HTTP. With a single replica, the per-start `secret_key` only logs users out when the pod restarts. It does not cause cross-worker mismatches.
- **Comment HTML:** `README.md:32` advertises "Custom comments on failures (supports html tags)". Comments (`item[6]`) render escaped everywhere (`tmetrics.html:102`, `eidtmetrics.html:89`, `failures.html:83`, `search.html:139`). `git log -S "|safe"` on templates finds no commit that ever used `|safe`. The README claim does not match the escaped rendering.
- **Jenkins retention jobs** (internal Jenkins API, read-only, personal admin token):
  - `QE RFhistoric - Delete History` is disabled (last build #34, 2021-11-01).
  - `QE RFhistoric - Delete History Pipeline` is enabled, last build #7 SUCCESS on 2026-12-02. Its parameters are `host`, `port`, `db_user` (defaults to a shared service account), `days_to_keep` (default 730) and `execute` (default `False`). Anyone who can build it controls the retention window, so it can delete all history. Its `TB_DELETION_LOG` audit records only the service account.
  - Neither job has a job-level `AuthorizationMatrixProperty`, so the global Jenkins security settings decide who can run them.
  - Anonymous users can read both jobs (`api/json` → 200). Anonymous `GET buildWithParameters` → 403 and `GET configure` → 403. Anonymous `GET build` → 405 only because the endpoint requires POST, which says nothing about permission.
  - Which logged-in users can run the job: see the per-identity probe below.
  - **Per-identity probe** (2026-12-22, GET only; on `buildWithParameters` 405 = has Build, 403 = denied):
    | Identity | Source | `whoAmI` groups | `GET buildWithParameters` | `GET configure` |
    |---|---|---|---|---|
    | anonymous | — | — | 403 | 403 |
    | personal admin | env token | 0 | 405 (can build) | 200 (can configure) |
    | shared service account | shared QE Vault path | 0 | 405 (can build) | 200 (can configure) |
  - The shared service account can both run the job and edit its configuration. Its credential is in a shared Vault path, so anyone who can read that path can trigger a full purge. The account name and path are on the Jira ticket.
  - Neither identity belongs to any group (0 groups besides `authenticated`), so access is granted per user or to all logged-in users, not through AD groups.
  - `GET /signup` → 200 and the page contains a sign-up form, so Jenkins self-registration is enabled. Per the IronGiant admin (2026-12-22), a newly self-registered account has **no** permissions until an admin adds it to a security group. Self-signup therefore does not grant job access.
  - The full global permission list is unavailable: no verified read endpoint exists, and Script Console reads are out of bounds.
- **"Add Test Run Comment" Jenkins job** (`view/Metrics/job/Add Test Run Comment`; the user identified this as the comment job in question):
  - Pipeline from `Accruent-Hub/cloudops-qa-automation-framework-roomba`, `Roomba/Projects/Metrics/RFHistoric/test_run_comments_pipeline.groovy` (branch `*/${framework_branch}`, default `master`). Last build #69 SUCCESS (2026-04-10). Enabled.
  - It does **not** write RF Historic MySQL `Test_Comment`. It writes `dbo.[test_run_comments]` (`Product_Name`, `Date`, `Comment`) in an internal MSSQL metrics database that feeds the Quality DVM Power BI report. The comment shows after the ~5:30am CST dataset refresh.
  - Parameters: `product` (choice), `date` (string), `comment` (string), and `framework_branch` (hidden, default `master`).
  - Access matches the delete job: anonymous can read (200) but not build or configure (403). The personal admin and shared service accounts can build (405) and configure (200). There is no job-level matrix. Self-signup grants no access (see above).
  - The Groovy `sh """..."""` interpolates `${params.comment}` (and `$date`, `$product`) directly into the shell command (`EXTENDED_COMMENT=$(echo "${env.BUILD_USER}: ${params.comment}")`). Shell metacharacters in a comment therefore run as shell commands on the build agent, inside the `withCredentials` block that exposes the MSSQL password. The payload details are on the Jira ticket.
  - The Groovy `environment` hard-codes the SQL server's private IP and a shared SQL login (details on the Jira ticket, not in this public repo).
  - `test_run_comments.py` (last commit `aa8ea3b`, 2026-09-22) uses parameterized `pyodbc` queries (`?`) at `:34-35`, `:42-43` and `:46-47`. It connects with `TrustServerCertificate=yes` (`:28`). Existing comments are appended with `", "` (`:41`).
  - The comment author comes from the `BuildUser` wrapper (`env.BUILD_USER`). An account with Configure, or a run with an edited `framework_branch`, can change the script that runs.

#### 11. Public-Repo Documentation Sweep (added to QE-7727 scope 2026-12-22)

- The repo is public. All `.context/**/*.md` docs and `docs/RELEASE.md` were scanned for secrets and internal infrastructure details.
- **Secrets:** none found (no tokens, keys, connection strings or passwords). The only passwords are the local-dev `password` values in `docker-compose.yml`, `tests/conftest.py` and `.github/copilot-instructions.md`.
- **Infrastructure details, now replaced with placeholders in this branch:**
  - the production phpMyAdmin URL
  - the production URL, registry host and other internal hostnames
  - the AKS context and namespace
  - pod names and full image digests
  - the Jenkins job count
- **Files changed:** 9 archived `.context` plan/research docs, plus `docs/RELEASE.md`. RELEASE.md now uses `<aks-context>`, `<namespace>`, `<prod-url>` and `<registry>`, with a note saying where to get the real values.
- **Still in public git history:** the earlier values. Editing the files does not remove them from history.
- **Not changed:**
  - the registry host in `.github/workflows/build-and-publish.yml:17-18`, which CI uses
  - the internal tool links in the nav bars of 7 templates (e.g. `dashboard.html:110-111`), which are part of the app's UI

---

### Code References
- `robotframework_historic/app.py:40-49` — GET project delete (`DROP DATABASE` via `%`).
- `robotframework_historic/app.py:64` — `len(user)` on the `fetchone()` result.
- `robotframework_historic/app.py:96,111-112` — form-supplied role; session name/email overwritten.
- `robotframework_historic/app.py:116-185` — `/newdb` formatted DDL/INSERT; `print` on error.
- `robotframework_historic/app.py:380-470` — unguarded comment-write POSTs; `eid` formatted into SQL.
- `robotframework_historic/app.py:474-488` — `/search` `.format()` LIKE query.
- `robotframework_historic/app.py:531-557` — `/compare` formatted SQL.
- `robotframework_historic/app.py:560-561` — `use_db` identifier formatting.
- `robotframework_historic/app.py:602-605` — per-start random `secret_key`.
- `robotframework_historic/args.py` — default credentials and bind host.
- `robotframework_historic/templates/dashboard.html:338,368` — Jinja values in JS.
- `robotframework_historic/templates/deldbconf.html:72`, `deleconf.html:79` — GET delete links.
- `scripts/migrate_qe7617.py:106` — `quote_ident` identifier pattern.
- `robotframework_historic/app.py:225,230,235` — aggregates that depend on `ONLY_FULL_GROUP_BY` being off.
- `robotframework_historic/app.py:601`, `tests/conftest.py:72` — inert `auth_plugin` config.
- `docker-compose.yml:6-7` — `mysql:5.7` pin and `NO_AUTO_CREATE_USER` sql-mode.
- `scripts/*.py` `charset="utf8"` — `migrate_qe7360.py:57`, `rollback_qe7360.py:39`, `migrate_qe7617.py:49`.
- `.github/instructions/*.instructions.md` — existing Flag/Accept review rules.

### Architecture Patterns
- One-file Flask app. No blueprints, no ORM, and raw `flask_mysqldb` cursors.
- One MySQL database per project. The project name is the database name. `robothistoric.TB_PROJECT` is the registry, and `accounts.TB_USERS` holds logins.
- Inline role guard `session.get("role") != "lead"` returning `"Forbidden", 403`. The template guard is `{% if session.get('role') == 'lead' %}`.
- Lint-era `noqa` comments mark every legacy formatted query.
- Pytest integration tests run against the Docker Compose stack (`tests/conftest.py`).

### Constraints Discovered
- The ticket forbids code changes. Output is ticket findings plus follow-up tickets for medium+ items.
- The `/<db>/` design means database identifiers come from URLs, so they cannot be bound as parameters. Only allow-listing or quoting applies (see `sql-parameterization.instructions.md`).
- Most users are unauthenticated (`.github/copilot-instructions.md`). Public routes must stay public.
- Ruff `0.17.8` with `S` rules is enforced in CI. Removing `noqa` will surface S608.
- No migration framework. Schema changes go through `scripts/` by hand.
- Accruent org: automatic Copilot review is unavailable (QE-7726). A manual pre-PR review is required.
- MySQL timeline (QE-7716): 5.7 → 8.0 in place now, then 8.4 before 8.0 standard support ends on 2027-01-31. Follow-up fixes must work on 5.7, 8.0 and 8.4 during the transition, and CI currently tests only 5.7.
- Moving to 8.4 requires every client to support `caching_sha2_password`. The external publisher is the blocker, not this repo.

### Potential Approaches
- Record findings as a severity table in a Jira comment, grouped as Security / Simplification / Duplication / Dead code, with `file:line` references from this document.
- Create follow-up tickets per medium+ cluster, excluding SQL parameterization and `db` allow-listing (already QE-7729). For example: GET-based deletes and CSRF; unguarded comment writes; `/register` session overwrite and `login` `None` handling; secret-key persistence, default credentials and HTTP-only ingress; CDN library upgrades with SRI; template base layout.
- Tag each finding with whether it blocks the upgrade, helps it, or is unrelated (section 9). Follow-ups that touch the same lines could be combined with the upgrade work, e.g. `use_db` quoting with reserved words, or the `/newdb` DDL with charset.
- Add a MySQL version matrix (5.7 / 8.0 / 8.4) to `pr-build.yml` so that follow-up fixes are validated against every target version. QE-7716 already ran these versions locally.
- Use CodeQL alerts (`.github/workflows/codeql.yml`) and `ruff --ignore-noqa` output as supporting evidence for the findings list.

### Open Questions
- None. The last question was answered on 2026-12-22: self-registered Jenkins accounts get no access until an admin adds them to a security group.

### Decisions and Recommendations (2026-12-22)
1. **Comment writes:** decided that unauthenticated users must **not** write `Test_Comment`. The three unguarded POST routes (`app.py:383-391`, `437-445`, `456-464`) are a finding. Whether any logged-in viewer can comment, or only Leads, is still a product decision. The Jenkins "Add Test Run Comment" job is a separate path that writes DVM comments to MSSQL, not to this app's database (section 10).
2. **Severity scale (recommended).** The ticket needs a follow-up for every finding rated Medium or above.
   | Severity | Definition | Follow-up |
   |---|---|---|
   | High | Exploitable by an unauthenticated user; loss or corruption of data or credentials | Ticket, next sprint |
   | Medium | Needs a login or an unusual precondition; integrity or availability impact; or a known CVE in a shipped dependency | Ticket |
   | Low | Defense in depth, hardening, or limited impact | Grouped ticket or backlog note |
   | Info | Duplication, dead code, style | Listed only |
   For example: High = unauthenticated SQL injection (QE-7729 scope) and unauthenticated comment writes. Medium = GET deletes without CSRF, logins over plain HTTP, vulnerable CDN libraries, and the `/register` session overwrite. **Delete History job access** is Medium: it needs an admin-granted Jenkins account or the shared service-account credential. **Add Test Run Comment** shell injection via `comment` is Medium: it needs Jenkins Build permission, and it exposes the SQL credential and the agent. Both are out of repo (IronGiant/Roomba), so file their follow-ups against Jenkins/Roomba. Low = `login` on a `None` user, the per-start `secret_key`, default CLI credentials. Info = template duplication and commented-out code.
3. **Sequencing (recommended).** The security fixes and QE-7718 (8.0) are independent. Neither needs to wait for the other.
   1. First, add a CI MySQL matrix (5.7 / 8.0 / 8.4) to `pr-build.yml`, so every follow-up is proven on all versions.
   2. Next, run QE-7718 (cost- and deadline-driven, low code impact) alongside QE-7729 and the High follow-ups.
   3. Last, QE-7719 (8.4), which is gated by the external publisher before 2027-01-31.
   Doing the security fixes first is also safe, because none of them depends on the MySQL version.
4. **New-project charset (recommended):** create new projects as `utf8mb4` explicitly (`CREATE DATABASE ... CHARACTER SET utf8mb4`) and set `MYSQL_CHARSET="utf8mb4"`. Leave existing `latin1` databases alone, since each project has its own database. Converting existing data would be a separate, optional migration. The publisher and the data sync should also be checked with utf8mb4 data as part of QE-7719.
5. **Secret key:** accepted (1 replica; users are logged out on pod restart). Recommended Low severity. Optionally read `SECRET_KEY` from the environment / a k8s secret, falling back to a random key.
