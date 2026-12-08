---
date: 2026-12-08
author: Neil Howell
domain: dependency-management
jira: QE-7716
scope: "docker-compose.yml, docker/init.sql, robotframework_historic/app.py, scripts/*.py, tests/conftest.py, requirements.txt, Dockerfile, tests/Dockerfile, .github/workflows/pr-build.yml"
status: complete
---

# Research: RF Historic MySQL 5.7 to 8.0 Upgrade Touchpoints
## Jira: QE-7716 — QE Admin 2026 | Estimate LOE and risks of upgrading RF Historic MySQL 5.7 to 8.0

### Research Question
What do we need to know to estimate the LOE and risks of moving RF Historic from MySQL 5.7 to 8.0? Specifically: where the MySQL version is pinned, how the app and scripts connect, which SQL is sensitive to 8.0 behaviour changes (SQL mode, aggregates, reserved words, charset/auth), and how local testing works.

### Summary
The 5.7 pin lives in one place in this repo: `docker-compose.yml:6`. The same service passes a `--sql-mode` list (`docker-compose.yml:7`) that includes `NO_AUTO_CREATE_USER`, a mode removed in MySQL 8.0. The app uses `flask_mysqldb` 2.0 (mysqlclient / `MySQLdb`) with default charset `utf8`. The `auth_plugin` config key set at `app.py:475` and `tests/conftest.py:72` is not read by `flask_mysqldb`; it has no effect on connections. Dashboard queries mix aggregate and non-aggregate columns without `GROUP BY` (`app.py:187-195`). The local `--sql-mode` omits `ONLY_FULL_GROUP_BY`. No SQL in the repo uses `GROUP BY`, `PASSWORD()`, or known 8.0 reserved words as identifiers. Schema DDL sets no engine, charset, or collation. The live Azure server (section 8) runs the same `sql_mode` as local compose. Its server and data charset is `latin1`, and every account uses `mysql_native_password`. A second app, `owaspzaphistoric`, also uses the server. The publisher and Roomba scripts run in Jenkins, not k8s (section 9). The publisher (`robotframework-historic-parser`) pins the 2019 `mysql-connector` 2.2.9 driver and is installed on the Windows nodes by Zoomba Setup. The delete pipeline uses `pymysql` over TLS. The data sync uses `mysql.connector` to read and `pyodbc` to write to MSSQL. Local Docker tests (section 11) show that the app passes on 8.0 and 8.4, that an in-place 5.7→8.0 volume upgrade preserves data, and that publisher 2.2.9 connects only while the server default auth stays `mysql_native_password`. Azure supports an irreversible in-place upgrade, and 8.0 standard support ends 2027-01-31 (section 12).

---

### Detailed Findings

#### 1. Ticket Context (from Jira)
- Production: Azure Database for MySQL 5.7 (prod RF Historic server), on extended support. 91 schemas, ~8.2 GB.
- Dependents: RFHistoric Data Sync to MSSQL, Delete History Pipeline, every RF Historic publisher (app service account).
- Scope: estimate only. Test the app, publisher, and Roomba scripts against 8.0 locally. Document the Azure upgrade path, downtime, rollback, cost of staying on 5.7, LOE, and a recommendation. Update the QE-7692 research doc.

#### 2. Local Database Service — `docker-compose.yml`
- `db` service: `image: mysql:5.7` (`:6`). Data volume `db_data` (`:9`). Seed `docker/init.sql` mounted to `docker-entrypoint-initdb.d` (`:10`). It runs only on first init of an empty volume.
- `command: --sql-mode="STRICT_TRANS_TABLES,NO_ZERO_IN_DATE,NO_ZERO_DATE,ERROR_FOR_DIVISION_BY_ZERO,NO_AUTO_CREATE_USER,NO_ENGINE_SUBSTITUTION"` (`:7`).
  - `NO_AUTO_CREATE_USER` was removed in 8.0. Setting it there is an error at server startup.
  - `ONLY_FULL_GROUP_BY` (in the 5.7 and 8.0 default mode) is absent from this list.
- App and tests connect as `root` / `password` (`:42-43`, `:56-57`). `phpmyadmin/phpmyadmin` is unpinned (`:23`).
- An existing 5.7 `db_data` volume would be reused by an 8.0 image (in-place data-dictionary upgrade) unless removed with `docker compose down -v`.

#### 3. Driver and Connection Configuration
- `requirements.txt`: `flask-mysqldb~=2.0.0` (pulls `mysqlclient`, built from source in the `python:3.14` image; `Dockerfile:1-10`, `tests/Dockerfile`).
- `app.py:2,15`: `from flask_mysqldb import MySQL, MySQLdb`; `mysql = MySQL(app)`.
- `app.py:469-475` `main()` sets `MYSQL_HOST/PORT/USER/PASSWORD` and `app.config['auth_plugin'] = 'mysql_native_password'`.
- `flask_mysqldb.MySQL.connect` (upstream `flask_mysqldb/__init__.py`) only reads `MYSQL_*` keys (`MYSQL_CHARSET` default `"utf8"`, `MYSQL_SQL_MODE`, `MYSQL_CUSTOM_OPTIONS`, etc.). It never reads `auth_plugin`. The client authenticates with whatever plugin the server account uses.
- `tests/conftest.py:21` opens raw `MySQLdb.connect(...)`. `:66-72` mirrors the app config, including the unused `auth_plugin` key.
- Scripts connect with `MySQLdb.connect(..., charset='utf8')`: `scripts/migrate_qe7360.py:52-57`, `rollback_qe7360.py:34-39`, `migrate_qe7617.py:44-49`, `rollback_qe7617.py`.
- In 8.0, `utf8` is an alias for deprecated `utf8mb3`. The default server charset changes to `utf8mb4` and the default auth plugin to `caching_sha2_password`.

#### 4. SQL Sensitive to 8.0 Behaviour
- **Mixed aggregate / non-aggregate, no GROUP BY** (`app.py:187-195`, `dashboard`):
  `select execution_pass, ROUND(MIN(execution_pass),2), ... from TB_EXECUTION order by execution_id desc;` (same for `execution_fail`, `execution_time`). Under `ONLY_FULL_GROUP_BY` these raise error 1140 in 5.7 and 8.0. They run locally and in prod because neither sql-mode includes that flag (section 8). If the Azure upgrade resets `sql_mode` to the 8.0 default, the dashboard breaks.
- `app.py:184` `SUM(...) ... COUNT(...) from TB_EXECUTION order by Execution_Id desc` is fully aggregated.
- Derived tables with `ORDER BY ... LIMIT` inside subqueries: `app.py:181` (dashboard) and `app.py:398` (flaky).
- `LIKE` against an INT column: `app.py:389` (`Execution_Id LIKE '%{name}%'`) in `search`.
- No `GROUP BY`, `PASSWORD()`, `ENCRYPT()`, `SQL_CALC_FOUND_ROWS`, or implicit `GROUP BY ... ASC/DESC` anywhere in `.py`/`.sql` files.
- Identifiers (`TB_*`, `Execution_*`, `Suite_*`, `Test_*`, `log_id`, `deleted_*`, `snapshot_*`, `name`, `email`, `password`, `role`) contain no 8.0 reserved words (`RANK`, `GROUPS`, `ROW`, `SYSTEM`, etc.).
- Dynamic SQL built with `%`/`.format` and DB names interpolated directly: `use_db` (`app.py:428-429`), `CREATE/DROP DATABASE` (`app.py:42,110`), `tmetrics`/`metrics`/`compare` queries (`app.py:325-416`).

#### 5. Schema Definitions
- `/newdb` (`app.py:107-146`) creates `TB_EXECUTION`, `TB_SUITE`, `TB_TEST` (with `idx_*_execution_id`), and `TB_DELETION_LOG`. No `ENGINE`, `CHARSET`, or `COLLATE` clauses, so all tables take server defaults.
- `docker/init.sql` creates `robothistoric`, `accounts` (`TB_USERS`), and project DBs `rf_full_data`, `roomba_sync_data`, `empty_project` (`:12-284`). No charset/engine clauses. `DATETIME DEFAULT CURRENT_TIMESTAMP` used in `TB_DELETION_LOG` (`:133`, `:208`, `:277`).
- Passwords in `accounts.TB_USERS` are bcrypt hashes produced in Python (`app.py:60,85`). No server-side password functions are used.

#### 6. Tests and CI
- `tests/` (pytest): `test_smoke.py`, `test_access_control.py`, `test_delete_flow.py`, `test_schema.py`. They run in the compose `tests` profile against the seeded `db` service (`docker-compose.yml:47-62`).
- `tests/test_schema.py:42` runs migration scripts with `MYSQL_PWD`.
- `.github/workflows/pr-build.yml:18-48` builds, `docker compose up -d`, waits for MySQL init with retries, runs `docker compose --profile test run --rm tests`, then `down -v`. CI therefore uses whatever image `docker-compose.yml:6` pins.

#### 7. Out-of-Repo Dependents (not inspectable here)
- RF Historic publisher (`robotframework-historic-parser`), which writes `TB_EXECUTION/TB_SUITE/TB_TEST` rows.
- Roomba sync (MySQL → MSSQL) and Delete History Pipeline scripts.
- Azure server parameters (`sql_mode`, `require_secure_transport`, charset, account auth plugins).

#### 8. Live Environment (az CLI + kubectl, 2026-12-08, read-only)
Hostnames, IPs, account names, and subscription details are kept out of this public repo; see the QE-7716 Jira ticket.

- **Azure server** (prod RF Historic server): Flexible Server, version `5.7` (`5.7.44-azure-log`), `Standard_B2s` Burstable, 64 GB storage, HA disabled, 12-day backup retention, geo-redundant backup enabled.
- **Server parameters:**
  - `sql_mode` = `ERROR_FOR_DIVISION_BY_ZERO,NO_AUTO_CREATE_USER,NO_ZERO_DATE,NO_ZERO_IN_DATE,STRICT_TRANS_TABLES`. This matches local compose: it includes `NO_AUTO_CREATE_USER` and excludes `ONLY_FULL_GROUP_BY`.
  - `character_set_server` = `latin1`, `collation_server` = `latin1_swedish_ci`.
  - `default_authentication_plugin` = `mysql_native_password`.
  - `lower_case_table_names` = `1`, `time_zone` = `+00:00`, `explicit_defaults_for_timestamp` = `ON`.
- **Data charset:** 93 schemas default to `latin1` and 3 to `utf8`. All 337 user tables are `InnoDB` / `latin1_swedish_ci`, and all 1,252 character columns are `latin1`.
- **Accounts:** every account in `mysql.user` (app, OWASP ZAP, admin, and system accounts) uses `mysql_native_password`.
- **Kubernetes** (internal QA cluster), with all three deployments 5 years old:
  - `rfhistoric-depl` runs the internal `rfhistoric:latest` image and connects to the server as the app service account.
  - `owaspzaphistoric-depl` runs the internal `owaspzaphistoric:latest` image against the same server with its own account. This is an additional dependent not named in the ticket.
  - `historic-phpmyadmin-depl` runs `phpmyadmin/phpmyadmin` (unpinned) against the server's internal DNS alias.
- **App pod client:** Python 3.14.10, mysqlclient 2.3.1, client lib MariaDB Connector/C 3.4.9. The plugin directory contains `caching_sha2_password.so` and `sha256_password.so`.
- No Roomba sync, delete pipeline, or publisher workloads were found in the cluster (deployments, statefulsets, cronjobs).

#### 9. Out-of-Repo Clients (Jenkins + Roomba repo, read-only)
"Roomba" is the `Accruent-Hub/cloudops-qa-automation-framework-roomba` repo. The RF Historic scripts live in `Roomba/Projects/Metrics/RFHistoric/` on branch `QE-7672`. On `master` they sit at `Roomba/Projects/Metrics/`.
- **Delete History Pipeline** (Jenkins job "QE RFhistoric - Delete History Pipeline"):
  - Pipeline script `RFHistoric_delete_history_pipeline.groovy` (SCM branch `*/QE-7672`), cron `H 6 1 * *`, agent label `robot_docker_small` (AKS pod).
  - Runs `RFHistoric_Delete_History.py`, which uses `pymysql.connect(..., ssl=tls_context(...))` against the Azure server FQDN as the app service account, password from Vault.
  - Dry run unless `execute`. Last build #7 was SUCCESS, a dry run, 730-day boundary.
- **Data Sync to MSSQL**:
  - `RFHistoric_data_sync_pipeline.groovy` (agent `robot_docker_small`, default source = the server's private IP) runs `RFHistoric_Data_Sync.py`.
  - The script reads with `mysql.connector.connect` (`SELECT * FROM tb_execution`) and writes to the reporting MSSQL server through `pyodbc` / ODBC Driver 18 for PowerBI.
  - It imports `Meridian_Data_Sync.py`, which also uses `mysql.connector` and shells out to `rfhistoricparser`.
  - The pipeline doesn't show which `mysql.connector` distribution is installed (`mysql-connector` vs `mysql-connector-python`).
- **Lucernex Jira sync**: `Lucernex_Data_Sync.py` shells out to `rfhistoricparser` using the server's internal DNS alias.
- **Publisher** (`Accruent/robotframework-historic-parser`):
  - `requirements.txt` pins `mysql-connector~=2.2.9`, the legacy PyPI package uploaded 2019-04-01.
  - `rfhistoricparser.py:189` calls `mysql.connector.connect(host, port, user, ...)` with no auth or ssl options.
  - SQL at `:207-243`: plain `INSERT INTO TB_EXECUTION/TB_SUITE/TB_TEST` and `UPDATE TB_PROJECT`. No `GROUP BY`.
- **Zoomba Setup** (Jenkins job "Zoomba Setup"):
  - Cron `H 1 1-31 1-12 1-5` (weekdays). Runs `Roomba/Helpers/Scripts/Packages.py` from `master` on the selected Windows nodes (e.g. `AllQAUtil1b`, `AllQAUtil1l`).
  - `Packages.py` installs `git+https://github.com/Accruent/robotframework-historic-parser` (`:16`) and `pymysql` (`:55`), so every Windows test node gets the publisher with `mysql-connector` 2.2.9.
  - Last build #2754 was SUCCESS: Python 3.14.7, `packages_exit=0`.

#### 10. Cost and phpMyAdmin (az Cost Management + kubectl, 2026-12-08, read-only)
- **Actual monthly cost** for the prod server (USD):

| Month | Compute (B2s) | Storage | Extended Support |
|---|---|---|---|
| 2026-06 | 41.62 | 6.26 | — |
| 2026-07 | 43.00 | 6.26 | — |
| 2026-08 | 43.00 | 6.26 | — |
| 2026-09 | 40.15 | 6.04 | 0.00 (free tier meter) |
| 2026-10 | 41.49 | 6.04 | 42.65 |
| 2026-11 | 40.15 | 6.04 | 41.33 |
| 2026-12 (to 12-07) | 9.37 | 1.36 | 9.64 |

- The Extended Support meter (`Extended Support vCore`) started billing in 2026-10. It runs about $41-43/month, roughly the same as compute, so the server costs about $90/month instead of about $48.
- **phpMyAdmin** (`historic-phpmyadmin-depl`): version 5.2.3 on PHP 8.3.36. The image is `phpmyadmin/phpmyadmin` (unpinned tag).

#### 11. Local Test Results (Docker, 2026-12-08)
Overrides were temporary files layered on `docker-compose.yml` (not committed). They used latin1 / `latin1_swedish_ci`, `lower_case_table_names=1`, and Azure's `sql_mode` minus `NO_AUTO_CREATE_USER`.

| Test | Server | Result |
|---|---|---|
| Fresh DB, app pytest | 8.0.46 | 64 passed, 2 xfailed (pre-existing QE-7656/7657). Root on `caching_sha2_password`; mysqlclient connected. |
| Publisher driver `mysql-connector` 2.2.9, server default auth `caching_sha2_password` | 8.0.46 | Both native and sha2 accounts fail: `Authentication plugin 'caching_sha2_password' is not supported`. `ssl_disabled` arg also unsupported in 2.2.9. |
| Same, with `--default-authentication-plugin=mysql_native_password` (Azure's current value) | 8.0.46 | Native account connects and INSERTs. Sha2 account still fails. App tests still pass. |
| In-place upgrade of a 5.7.44 data volume | 5.7.44 → 8.0.46 | Completed in ~2 min on seed data. Row counts, latin1 collations, and `mysql_native_password` accounts preserved. App tests 64 passed, 2 xfailed. |
| Fresh DB, app pytest + publisher driver, `--mysql-native-password=ON` | 8.4.13 | App: 64 passed, 2 xfailed. Publisher native account fails (server default auth is `caching_sha2_password`; 8.4 drops `default_authentication_plugin`). |

#### 12. Azure Upgrade Path and Support Policy (Microsoft Learn)
- Version policy (`concepts-version-policy`, updated 2026-09-16):
  - 5.7: standard support ended 2026-09-30; extended support 2026-10-01 to 2029-03-31.
  - 8.0: standard support ends 2027-01-31; extended support 2027-02-01 to 2029-05-31.
  - 8.4 (8.4.9) is GA. Extended support is auto-enrolled and charged; stopped servers are not charged.
- Major version upgrade (`flexible-server/how-to-upgrade`, updated 2026-12-04):
  - In-place 5.7 → 8.0; server name and connection strings unchanged. Downtime depends on size and table count.
  - Irreversible. Rollback = restore from an on-demand backup taken before the upgrade.
  - Portal **Validate** and Oracle Upgrade Checker are available. `NO_AUTO_CREATE_USER` warnings on `mysql.az_*` procedures can be ignored.
  - Burstable SKUs are temporarily moved to General Purpose during the upgrade.
  - Microsoft suggests a dry run on a PITR-restored copy first.
  - Legacy client libraries may fail authentication after upgrade.
  - An Azure Policy with Modify effect can raise `UpdateServerVersionTogetherWithOtherPropertiesNotAllowed`.

---

### Code References
- `docker-compose.yml:6` — `image: mysql:5.7`
- `docker-compose.yml:7` — `--sql-mode` incl. `NO_AUTO_CREATE_USER`, excl. `ONLY_FULL_GROUP_BY`
- `docker-compose.yml:9-10` — data volume and seed mount
- `requirements.txt:4` — `flask-mysqldb~=2.0.0`
- `robotframework_historic/app.py:2,15` — driver import and init
- `robotframework_historic/app.py:107-146` — `/newdb` DDL (no engine/charset)
- `robotframework_historic/app.py:181-197` — dashboard aggregates (non-aggregated column without GROUP BY at 187-195)
- `robotframework_historic/app.py:389` — `LIKE` on INT `Execution_Id`
- `robotframework_historic/app.py:428-429` — `use_db` string-interpolated `USE`
- `robotframework_historic/app.py:469-475` — connection config and unused `auth_plugin` key
- `tests/conftest.py:21,66-72` — test connection config
- `scripts/migrate_qe7360.py:52-57`, `scripts/migrate_qe7617.py:44-49` — `charset='utf8'`
- `docker/init.sql:12-284` — seed schemas
- `.github/workflows/pr-build.yml:18-48` — CI compose run

### Architecture Patterns
- One MySQL server hosts `robothistoric` (project registry), `accounts` (users), and one database per project with identical `TB_*` tables.
- All DB access goes through `flask_mysqldb` / `MySQLdb` cursors. There is no ORM and no migration framework. Schema changes ship as per-project scripts in `scripts/` that iterate `robothistoric.TB_PROJECT`.
- Local and CI testing use the single compose file, so changing the pinned image changes both.

### Constraints Discovered
- MySQL 8.0 rejects `NO_AUTO_CREATE_USER` in `sql_mode`, so `docker-compose.yml:7` must change for an 8.0 container to start.
- Dashboard queries depend on `ONLY_FULL_GROUP_BY` being disabled (in both 5.7 and 8.0).
- `auth_plugin` setting is inert. Auth compatibility depends on mysqlclient/libmysqlclient support for `caching_sha2_password` or on server accounts using `mysql_native_password` (disabled by default in 8.4, removed in 9.0).
- Clients default to `utf8` (utf8mb3), while 8.0 server defaults are `utf8mb4` / `utf8mb4_0900_ai_ci`. New tables from `/newdb` would get 8.0 defaults, and existing tables keep their 5.7 charset.
- Seed data only reloads on a fresh volume.
- The publisher, Roomba scripts, and Azure settings must be tested outside this repo.

### Potential Approaches
- Local test: change `docker-compose.yml:6` to `mysql:8.0`, drop `NO_AUTO_CREATE_USER` from `:7`, then run `docker compose down -v`, `up -d`, and `--profile test run --rm tests`. Separately, test an in-place upgrade on an existing 5.7 volume.
- Auth: rely on `caching_sha2_password` support in the built mysqlclient, or create accounts with `mysql_native_password` (8.0 only). Either way, `auth_plugin` would need to go through `MYSQL_CUSTOM_OPTIONS` to take effect.
- SQL mode: keep an explicit `sql_mode` without `ONLY_FULL_GROUP_BY` on server/session (`MYSQL_SQL_MODE`), or rewrite the three dashboard queries.
- Azure: in-place major version upgrade vs new 8.0 flexible server plus data migration (per ticket AC).

### Open Questions
- Answered (section 8): Azure `sql_mode`, charset/collation, and account auth plugins. The app pod's client library ships the `caching_sha2_password` plugin. It still needs a test against an 8.0 server over a non-TLS connection, since that path needs RSA key exchange or a cached first login.
- How do the latin1 server/data defaults behave after an 8.0 upgrade, which keeps existing latin1 while 8.0 defaults to utf8mb4? Will Azure carry `character_set_server` over?
- Answered (section 9): where the publisher, sync, and delete jobs run and which drivers they use.
- Scope decisions (user, 2026-12-08):
  - `owaspzaphistoric` is out of scope because OWASP ZAP is no longer used.
  - `historic-phpmyadmin-depl` stays in scope. It provides DB access without a local MySQL Workbench, so it must keep working against 8.0.
- Answered (section 11): publisher 2.2.9 works on 8.0 only while the server default auth stays `mysql_native_password`; it fails on 8.4 defaults.
- Answered (section 12): Azure upgrade path, rollback, and support end dates.
- Which `mysql.connector` distribution is in the `robot_docker_small` image used by the data sync?
- Actual in-place upgrade downtime for ~8.2 GB across 91 schemas on Azure (only measurable via a PITR-restored copy).
- phpMyAdmin 5.2.3 against 8.0 was not exercised live; 5.2.x lists 8.0 as supported upstream.

### Recommendation and LOE
This ticket has no plan phase, so the recommendation is recorded here (ticket AC).

**Recommendation: upgrade, in two steps. Do not stay on 5.7.**
1. **Now: in-place Azure upgrade 5.7 → 8.0.** It keeps connection strings, the latin1 data, the `mysql_native_password` accounts, and the server default auth. That keeps publisher 2.2.9 working (section 11). It also stops the ~$42/month extended support charge (~$500/year).
2. **Before 2027-01-31: 8.0 → 8.4.** 8.0 standard support ends then, and extended support charges would start again. This step needs every client off `mysql_native_password`, and so needs:
   - the publisher (`robotframework-historic-parser`) moved from `mysql-connector` 2.2.9 to a current `mysql-connector-python`, released and reinstalled on the Windows nodes by Zoomba Setup;
   - the data-sync driver confirmed.

Staying on 5.7 costs about $500/year through 2029-03-31 and gets security fixes only.

**LOE estimate (one engineer):**
| Work | Estimate |
|---|---|
| Step 1: on-demand backup, PITR copy, portal Validate, dry-run upgrade on the copy (measure downtime), smoke test app/publisher/delete/sync/phpMyAdmin against the copy | 1 day |
| Step 1: scheduled prod upgrade + verification; update `docker-compose.yml` to `mysql:8.0` and drop `NO_AUTO_CREATE_USER` | 0.5 day |
| Step 2: publisher driver bump, release, Zoomba Setup rollout, Roomba driver check | 1-2 days |
| Step 2: 8.0 → 8.4 dry run + prod upgrade, switch accounts to `caching_sha2_password`, compose to `mysql:8.4` | 1 day |
| **Total** | **~3.5-4.5 days** |

**Risks:**
- **Irreversible upgrade.** Rollback is restoring the pre-upgrade backup, which loses any results published after it. Schedule the upgrade outside the hours when Jenkins publishes results.
- **Downtime is unknown.** Measure it on the PITR copy.
- **Old clients.** Any client not inventoried here may still use a pre-8.0 driver.
- **`sql_mode` reset.** If the upgrade changes `sql_mode` to the 8.0 default (which includes `ONLY_FULL_GROUP_BY`), the dashboard queries (`app.py:187-195`) fail with error 1140. Check `sql_mode` after the dry run.
- **Step 2 deadline.** Step 2 depends on a publisher release and a Zoomba Setup rollout to every Windows node, and must finish before 2027-01-31 (~7 weeks). If it slips, stay on 8.0 extended support (~$42/month) until the publisher ships, then upgrade to 8.4.
- **Charset defaults.** New `/newdb` projects may get 8.0's utf8mb4 defaults if Azure resets `character_set_server`. Check this after the dry run.
