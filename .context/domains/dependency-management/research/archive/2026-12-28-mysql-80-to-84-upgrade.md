---
date: 2026-12-28
author: Neil Howell
domain: dependency-management
jira: QE-7719
scope: "docker-compose.yml, robotframework_historic/app.py, tests/conftest.py, scripts/*.py, Dockerfile, .github/workflows/pr-build.yml, robotframework-historic-parser, Zoomba Setup, Roomba RFHistoric scripts, Azure prod RF Historic MySQL server"
status: complete
---

# Research: RF Historic MySQL 8.0 to 8.4 Upgrade and Publisher Driver Replacement
## Jira: QE-7719 — QE Admin 2027 | Upgrade RF Historic MySQL 8.0 to 8.4 and replace legacy publisher driver

### Research Question
What do we need to know to fix QE-7719: replace the publisher's legacy `mysql-connector` 2.2.9, upgrade the RF Historic Azure MySQL server from 8.0 to 8.4, move accounts to `caching_sha2_password`, and move `docker-compose.yml` to `mysql:8.4`?

### Summary
This is Step 2 of the plan in QE-7716 ([2026-12-08-mysql-57-to-80-upgrade.md](archive/2026-12-08-mysql-57-to-80-upgrade.md) §Potential Approaches). QE-7718 ([2026-12-23-mysql-80-in-place-upgrade.md](archive/2026-12-23-mysql-80-in-place-upgrade.md)) is done in this repo: `docker-compose.yml:6-7` now runs `mysql:8.0` with prod-matching flags, including `--default-authentication-plugin=mysql_native_password`. MySQL 8.4 removed that server option. The app uses `flask-mysqldb` 3.0 over `mysqlclient`, and its `auth_plugin` config key is inert. Prod now runs `8.0.46-azure`. Its server default auth and all 6 user accounts still use `mysql_native_password`. The publisher (parser `master`) still pins `mysql-connector` 2.2.9, which fails on 8.4 (QE-7716 §11). The Jenkins `robot_jenkins_executor` image also ships 2.2.9 through the parser, so the Roomba Data Sync job uses the same legacy driver. Delete History uses PyMySQL 1.2.4 with `cryptography`.

---

### Detailed Findings

#### 1. Ticket Scope and Acceptance Criteria (Jira)
- Context: 8.0 standard support on Azure ends 2027-01-31. Extended support charges start 2027-02-01. 8.4 no longer lets `mysql_native_password` be the server default auth plugin.
- Scope: publisher driver, Zoomba Setup on the Windows nodes, Roomba RFHistoric scripts, the Azure server, and `docker-compose.yml`. It depends on the 5.7 to 8.0 ticket (QE-7718). LOE ~2-3 days.
- AC:
  1. Replace `mysql-connector` 2.2.9 in the publisher with a current `mysql-connector-python`, release it, and roll it out through Zoomba Setup.
  2. Confirm that the drivers in the Roomba delete and data-sync jobs support `caching_sha2_password`.
  3. Dry-run 8.0 to 8.4 on a PITR copy, then upgrade prod before 2027-01-31.
  4. Move the accounts to `caching_sha2_password`, and confirm that the app, the publisher, the Roomba jobs, and phpMyAdmin connect.
  5. Update `docker-compose.yml` to `mysql:8.4` and confirm that CI passes.

#### 2. Local Compose (as of commit `0819022`)
- `docker-compose.yml:6`: `image: mysql:8.0`.
- `docker-compose.yml:7`: `--sql-mode` without `NO_AUTO_CREATE_USER`, plus `--character-set-server=latin1 --collation-server=latin1_swedish_ci --lower-case-table-names=1 --default-authentication-plugin=mysql_native_password`.
- `docker-compose.yml:13-16`: root and `username` accounts are created by the image entrypoint with the server's default auth plugin.
- `docker-compose.yml:23`: phpMyAdmin uses the unpinned `phpmyadmin/phpmyadmin` image.
- `docker-compose.yml:68`: named volume `db_data`. CI always starts from a fresh volume (QE-7718 §3).
- In 8.4, `--default-authentication-plugin` is removed (QE-7716 §11 test row: "8.4 drops `default_authentication_plugin`"). The 8.4 local test used `--mysql-native-password=ON` instead.

#### 3. App Connection (this repo)
- `robotframework_historic/app.py:2`: `from flask_mysqldb import MySQL, MySQLdb`. `requirements.txt:3`: `flask-mysqldb~=3.0.0` (QE-7758).
- `app.py:595-604`: sets `MYSQL_HOST`, `MYSQL_PORT`, `MYSQL_USER`, `MYSQL_PASSWORD`, `MYSQL_DB`, `MYSQL_CHARSET="utf8"`, and `auth_plugin="mysql_native_password"`, then calls `mysql.init_app(app)`. flask-mysqldb doesn't read `auth_plugin`.
- `Dockerfile:1`: `FROM python:3.14`, then `pip install .`. QE-7716 §8 found that the app pod's client is mysqlclient 2.3.1 on MariaDB Connector/C 3.4.9, which ships `caching_sha2_password.so`.
- QE-7716 §11: app pytest passed on 8.0.46 with root on `caching_sha2_password`, and on 8.4.13 (64 passed, 2 xfailed).

#### 4. Tests and Scripts (this repo)
- `tests/conftest.py:9-12`: `SQLHOST`, `PORT`, `USERNAME`, `PASSWORD` env vars, defaulting to `db`/3306/`root`/`password`.
- `tests/conftest.py:21-22`: raw `MySQLdb.connect(...)` with no auth options. `:66-76`: app config, including the inert `auth_plugin` key at `:74`.
- `tests/test_schema.py:42`: runs a subprocess with `MYSQL_PWD`.
- Migration scripts use `MySQLdb.connect` with `charset='utf8'`: `scripts/migrate_qe7360.py:52`, `scripts/rollback_qe7360.py:34`, `scripts/migrate_qe7617.py:44`, `scripts/rollback_qe7617.py`.
- `.github/workflows/pr-build.yml:35-66`: builds the image, runs `docker compose up -d`, waits for MySQL with retries (`:43`), runs the `tests` profile, and tears down.

#### 5. Publisher (Accruent/robotframework-historic-parser `master`, verified 2026-12-28)
- Last push 2026-12-03. `requirements.txt`: `robotframework>=6.0`, `setuptools~=84.0.0`, `mysql-connector~=2.2.9` (the legacy PyPI package from 2019). `setup.py`: `python_requires='>=3.10'`, `install_requires=REQUIREMENTS`.
- `rfhistoricparser.py:6` imports `mysql.connector`.
- `rfhistoricparser.py:186-198` (`connect_to_mysql_db`): `mysql.connector.connect(host, port, user, passwd, database)` with no auth or ssl options. On any exception, it prints the error (`:198`) and returns `None`.
- Every report type (RF, allure, junit, statistics) opens two connections through this function: the project DB and `robothistoric`.
- QE-7716 §11: with server default auth `caching_sha2_password`, 2.2.9 fails for both native and sha2 accounts (`Authentication plugin 'caching_sha2_password' is not supported`).

#### 6. Package Install Paths (Roomba `master`, verified 2026-12-28)
- `Roomba/Helpers/Scripts/Packages.py:16` installs `git+https://github.com/Accruent/robotframework-historic-parser`, and `:55` installs `pymysql`. `Packages_AppsLib.py:50` also installs `pymysql`.
- The parser is installed from its default branch, so a parser merge reaches a node on its next package install.

#### 7. Roomba RFHistoric Jobs (Roomba `master`, verified 2026-12-28)
- QE-7672 is merged. `Roomba/Projects/Metrics/RFHistoric/` on `master` holds both pipelines and scripts.
- Both pipelines run on label `robot_docker_small`, container `robot-docker` (`RFHistoric_data_sync_pipeline.groovy:3,18`, `RFHistoric_delete_history_pipeline.groovy:5,28`).
- The last `RFHistoric Data Sync` build ran on pod template `aks_test_executor_small`, with container `robot-docker` image `proget.accruentsystems.com/qe_docker/library/robot_jenkins_executor:latest`.
- **Image build** (Roomba `master`): `.github/workflows/docker-build.yml` builds `Roomba/Projects/Docker/Dockerfile` and pushes `robot_jenkins_executor`.
  - Triggers: a push to `master` touching `Roomba/Projects/Docker/**` or the workflow (`:4-7`), a weekly cron at `0 6 * * 6` (Saturday 06:00 UTC, `:11`), and `workflow_dispatch` (`:12`), which can push a non-`latest` tag for branch validation (`:15-19`).
  - `Roomba/Projects/Docker/requirements.txt:2` installs `https://github.com/Accruent/robotframework-historic-parser/tarball/master`, and `:35` installs `pymysql`. `Dockerfile:84` runs `pip install -r` with `--upgrade`, and `Dockerfile:151-153` checks that `rfhistoricparser` exists and imports.
  - So the image's `mysql-connector` comes from the parser's pin. A parser `master` change reaches the image on its next build.
  - `Roomba/Projects/Docker/rfhistoric-parser.sh:1` calls `rfhistoricparser`, so container-based test runs also publish through the image, not only the Windows nodes.
- **Image contents** (local `docker run` of `:latest`, digest `sha256:ba09fc2d…`): Python 3.14.11, `mysql-connector` 2.2.9, `PyMySQL` 1.2.4, `cryptography` 51.0.1, `robotframework-historic-parser` 0.2.2. `import mysql.connector` resolves to 2.2.9. The image gets `mysql-connector` from the parser's pin.
- Delete History (`RFHistoric_Delete_History.py:17,217-222`): `pymysql.connect(..., ssl=tls_context(args.ssl_ca))` over TLS. PyMySQL with `cryptography` supports `caching_sha2_password`.
- Data Sync (`RFHistoric_Data_Sync.py:9,147`, `Meridian_Data_Sync.py:4,65,82`): `mysql.connector.connect(...)` with no auth or ssl options, so it runs on the image's 2.2.9. The `source` parameter defaults to the server's private IP (`RFHistoric_data_sync_pipeline.groovy:7`).

#### 8. Azure Server (az CLI and app-pod query, 2026-12-28, read-only)
Names and addresses are kept out of this public repo; see the Jira ticket.
- `az mysql flexible-server` reports version `8.0.21`, `Standard_B2s`, state `Ready`. `SELECT VERSION()` returns `8.0.46-azure`, so QE-7718's in-place upgrade is done.
- Parameters:
  - `default_authentication_plugin` = `mysql_native_password`, writable; allowed values `mysql_native_password`, `sha256_password`, `caching_sha2_password`.
  - `authentication_policy` and `mysql_native_password` do not exist as server parameters on 8.0 (ResourceNotFound).
  - `sql_mode` = `ERROR_FOR_DIVISION_BY_ZERO,NO_ZERO_DATE,NO_ZERO_IN_DATE,STRICT_TRANS_TABLES`. No `ONLY_FULL_GROUP_BY`; `NO_AUTO_CREATE_USER` is gone.
  - `character_set_server` = `latin1`. `lower_case_table_names` = 1 (read-only). `require_secure_transport` = `OFF`. `@@have_ssl` = `YES`.
- Accounts: `mysql.user` (excluding `mysql.*` and `azure*`) has 6 rows across 4 users, and **all use `mysql_native_password`**, including the app service account.
- No on-demand backups are listed.
- App pod client: `mysqlclient` 2.3.2 on Connector/C 3.4.10.
- phpMyAdmin pod: phpMyAdmin 5.2.3 on PHP 8.3.36 with `mysqlnd` 8.3.36.
- From QE-7718 §6b/§7: the server is VNet-integrated with public access disabled, and the delegated subnet fits one PITR copy. The upgrade is in place and irreversible; rollback is a restore. Burstable moves to General Purpose during the upgrade. k8s clients reach the server by DNS alias.

---

#### 9. Other `mysql.connector` Users (GitHub code search and DB query, 2026-12-28)
- Across Accruent and Accruent-Hub, the only other users are OWASP ZAP Historic:
  - Accruent/owasp-zap-historic-parser: `requirements.txt:5` pins `mysql-connector~=2.2.9`, and `owasp_zap_historical.py:369-373` connects with `passwd=`.
  - Roomba `Roomba/Helpers/Scripts/owasp_zap_historical.py:215-219` has the same connect call.
- ZAP has 10 `*owaspzap` schemas on the same server, with the newest row dated 2022-10-20. It uses the `ozhsvcselenium` account.
- ZAP was dropped company-wide in 2022 (moved to Veracode). It's absent from Roomba `Packages.py`, from the executor image's `requirements.txt`, and from the image's installed packages. It is **out of scope**.
- Parser tests: `test/db_test.py:18` asserts the `passwd=` argument. `test/rfhistoricparser_test.py` patches `mysql.connector.connect`.

---

### Code References
- `docker-compose.yml:6` — `image: mysql:8.0`
- `docker-compose.yml:7` — `--sql-mode`, latin1, `lower-case-table-names`, `--default-authentication-plugin=mysql_native_password`
- `docker-compose.yml:13-16` — entrypoint-created accounts
- `docker-compose.yml:23` — unpinned phpMyAdmin image
- `robotframework_historic/app.py:595-604` — connection config and inert `auth_plugin`
- `requirements.txt:3` — `flask-mysqldb~=3.0.0`
- `Dockerfile:1,10` — `python:3.14` base, `pip install .`
- `tests/conftest.py:9-12,21-22,66-76` — test DB env, raw connection, app config
- `scripts/migrate_qe7360.py:52`, `scripts/rollback_qe7360.py:34`, `scripts/migrate_qe7617.py:44` — script connections
- `.github/workflows/pr-build.yml:35-66` — CI compose run
- `robotframework-historic-parser: requirements.txt` — `mysql-connector~=2.2.9`
- `robotframework-historic-parser: rfhistoricparser.py:186-198` — `connect_to_mysql_db`, which swallows connect errors
- Roomba `Roomba/Helpers/Scripts/Packages.py:16,55`, `Packages_AppsLib.py:50` — parser and pymysql installs
- Roomba `RFHistoric_Data_Sync.py:147`, `Meridian_Data_Sync.py:65` — `mysql.connector` connects (2.2.9 in image)
- Roomba `RFHistoric_Delete_History.py:217-222` — `pymysql` TLS connect
- Roomba `RFHistoric_data_sync_pipeline.groovy:3,7,18`, `RFHistoric_delete_history_pipeline.groovy:5,28` — agent label, source default, container

### Architecture Patterns
- One server hosts `robothistoric`, `accounts`, and one database per project.
- Clients connect by hostname, alias, or IP. None pins a server version or auth plugin.
- The DB image pin and server flags live only in `docker-compose.yml`, which local and CI share.
- The publisher is installed from git by Zoomba Setup, so a parser-repo merge rolls out on the next Zoomba Setup run.
- The Jenkins executor image installs the parser from `master` (Roomba `Roomba/Projects/Docker/requirements.txt:2`) and rebuilds weekly, so its MySQL driver follows the parser's pin.

### Constraints Discovered
- 8.4 rejects `--default-authentication-plugin`. Keeping it at `docker-compose.yml:7` stops the 8.4 container from starting.
- Publisher 2.2.9 can't authenticate against an 8.4 server default.
- All accounts must move off `mysql_native_password` before or with the upgrade. 9.x removes the plugin.
- Data Sync and container-based publishing run on `mysql-connector` 2.2.9 from `robot_jenkins_executor:latest` until the image is rebuilt after the parser change (weekly Saturday cron or `workflow_dispatch`).
- The publisher's `connect_to_mysql_db` returns `None` on auth failure, so the failure surfaces later as an attribute error rather than at connect.
- All 6 prod accounts are `mysql_native_password` today.
- The deadline is 2027-01-31, and rollback loses results published after the backup.

### Potential Approaches
- Publisher: swap `mysql-connector~=2.2.9` for `mysql-connector-python` in the parser repo, release, then rerun Zoomba Setup.
- Executor image: after the parser merge, run Roomba `docker-build.yml` (`workflow_dispatch`) or wait for the Saturday cron, so Data Sync and container publishing pick up the new driver.
- Compose: set `:6` to `mysql:8.4` (or a pinned `8.4.x`), and drop or replace `--default-authentication-plugin` at `:7` (for example `--mysql-native-password=ON`, as in QE-7716 §11, or no auth flag).
- Accounts: `ALTER USER ... IDENTIFIED WITH caching_sha2_password BY ...` per account, on the copy first, then prod.
- Azure: on-demand backup, PITR copy, Validate, dry-run upgrade and smoke test, prod upgrade, then check parameters (same sequence as QE-7718).

### Open Questions
- Answered (§7): the executor image ships `mysql-connector` 2.2.9 (from the parser), PyMySQL 1.2.4 and `cryptography` 51.0.1.
- Answered (§8): 6 accounts across 4 users, all `mysql_native_password`.
- Answered (§7): the image is built by Roomba `.github/workflows/docker-build.yml` and installs the parser from `master`.
- Whether `mysql-connector-python` and PyMySQL complete a first `caching_sha2_password` login over a non-TLS connection (`require_secure_transport` OFF). That path needs RSA key exchange; only a test against an 8.4 server can confirm it.
- Which auth parameters Azure exposes on 8.4. The 8.0 server has no `authentication_policy` parameter, and Azure's 8.4 parameter list can only be read from an 8.4 server (for example the PITR copy after its dry-run upgrade).
- Whether phpMyAdmin 5.2.3 / `mysqlnd` 8.3.36 logs in with `caching_sha2_password` without TLS. `mysqlnd` supports the plugin, but only a test confirms the non-TLS path.
