---
date: 2026-12-28
author: Neil Howell
domain: dependency-management
jira: QE-7719
research: .context/domains/dependency-management/research/archive/2026-12-28-mysql-80-to-84-upgrade.md
status: complete
phases: 5
---

# QE-7719: RF Historic MySQL 8.0 to 8.4 and Publisher Driver Replacement — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan phase by phase. Steps use checkbox (`- [ ]`) syntax for tracking. Phases 3-4 are operator-run Azure work; record evidence in the Jira ticket, not in this public repo.

## Overview
Replace the publisher's legacy `mysql-connector` 2.2.9 with `mysql-connector-python`, and roll it out to the Windows nodes (Zoomba Setup) and the Jenkins executor image (Roomba `docker-build.yml`). Rehearse 8.0 → 8.4 on a PITR copy, which also decides the order of the prod work (Path A or B below). Upgrade prod before 2027-01-31, move all accounts to `caching_sha2_password`, and move local/CI to `mysql:8.4`. No app code changes, so no app release.

---

## Current State Analysis

*(Full details in the research artifact.)*

- Prod: `8.0.46-azure` (`az` reports `8.0.21`), `Standard_B2s`. `default_authentication_plugin=mysql_native_password` (writable). `sql_mode` has no `ONLY_FULL_GROUP_BY`. `character_set_server=latin1`, `lower_case_table_names=1`, `require_secure_transport=OFF`. No on-demand backup.
- Accounts: 6 rows across 4 users in `mysql.user`, all `mysql_native_password`. Names are in Jira.
- Publisher (Accruent/robotframework-historic-parser `master`): `requirements.txt` pins `mysql-connector~=2.2.9`. `rfhistoricparser.py:186-198` (`connect_to_mysql_db`) calls `mysql.connector.connect(host, port, user, passwd, database)` and returns `None` on error.
- Rollout paths, both from parser `master`:
  - Windows nodes: Roomba `Roomba/Helpers/Scripts/Packages.py:16` (Zoomba Setup).
  - Executor image `robot_jenkins_executor:latest`: Roomba `Roomba/Projects/Docker/requirements.txt:2`, built by `.github/workflows/docker-build.yml` on push, the Saturday 06:00 UTC cron, or `workflow_dispatch`. The image currently has `mysql-connector` 2.2.9, PyMySQL 1.2.4, `cryptography` 51.0.1, and parser 0.2.2.
- Other connections:
  - Data Sync (`RFHistoric_Data_Sync.py:147`, `Meridian_Data_Sync.py:65`) uses `mysql.connector` from the image, no TLS, and connects by private IP.
  - Delete History uses PyMySQL over TLS.
  - The app uses `mysqlclient` 2.3.2 / Connector/C 3.4.10.
  - phpMyAdmin 5.2.3 / `mysqlnd` 8.3.36.
- Local/CI: `docker-compose.yml:6` is `mysql:8.0`. `:7` passes `--default-authentication-plugin=mysql_native_password`, which 8.4 rejects at startup.
- QE-7718 lessons:
  - The upgrade pre-check fails on incompatible `sql_mode` values.
  - The upgrade reset `character_set_server` to `UTF8MB4`.
  - The portal's "Rollback to previous compute tier" option returned B2s automatically.

## Desired End State

- Parser `master` depends on `mysql-connector-python`, not `mysql-connector`. The Windows nodes and `robot_jenkins_executor:latest` both have it.
- Prod reports `8.4.x`, with `character_set_server=latin1`, `lower_case_table_names=1`, and `sql_mode` unchanged.
- All accounts use `caching_sha2_password`. The app, the publisher (Windows and container), Data Sync, Delete History and phpMyAdmin all connect.
- `docker-compose.yml` runs `mysql:8.4` without `--default-authentication-plugin`, and `build-and-smoke` and `lint` pass on the PR.

## What We're NOT Doing

- No app SQL, connection-config, or script changes. The inert `auth_plugin` key at `app.py:603` and `tests/conftest.py:74` stays.
- No TLS enforcement change (`require_secure_transport` stays `OFF`).
- No change to the publisher's error handling (`connect_to_mysql_db` still returns `None` on error) or its SQL.
- No k8s manifest changes; the in-place upgrade keeps the server name.
- No 9.x work.
- No OWASP ZAP work. The company moved to Veracode in 2022. Out of scope: Accruent/owasp-zap-historic-parser (pins `mysql-connector~=2.2.9`), Roomba `Roomba/Helpers/Scripts/owasp_zap_historical.py`, the `ozhistoric` pod, and its 10 `*owaspzap` schemas (last write 2022-10-20). ZAP is not in Roomba `Packages.py` or the executor image. The ZAP service account still moves to sha2 with the rest, and ZAP isn't expected to connect afterwards.

---

## Implementation Approach

**Order decision (decided 2026-12-28: plan both, decide after the dry run):**
- **Path A — sha2 only.** The driver is rolled out first (Phases 1-2). Prod is upgraded to 8.4, and all accounts move to `caching_sha2_password` in the same window.
- **Path B — native fallback.** Prod is upgraded to 8.4 with the 8.4 `mysql_native_password` plugin kept ON, so 2.2.9 stays working. The accounts move after the rollout finishes, and then the plugin is turned off.
- **Decision rule (Phase 3):**
  - If Phases 1-2 are done and all sha2 smoke checks pass on the copy → **Path A**.
  - If the rollout isn't done by **2027-01-22**, and the copy shows Azure 8.4 exposes a `mysql_native_password` server parameter that can be ON → **Path B**.
  - If neither holds → stop and escalate in Jira. Staying on 8.0 means extended support charges from 2027-02-01.

**My calls (correct me if wrong):**
- The parser uses `mysql-connector-python~=9.5` with no upper pin beyond the compatible-release operator. It passes `password=` instead of the deprecated `passwd=`. It bumps the parser to `0.3.0` and publishes GitHub release `v0.3.0` from the release-drafter draft (decided 2026-12-29). There's no PyPI publish, because both rollout paths install from git `master`.
- The parser repo is in the Accruent org, so push with gh user `neiljhowell` and switch back to `Neil-Howell_fortive` afterwards.
- The unused legacy account is treated like any other: it moves to sha2 and isn't deleted. Account cleanup is out of scope.
- Account passwords for `ALTER USER` come from Vault and the k8s secret. They're never written to this repo or to Jira.
- Smoke test the copy the same way as QE-7718: a temp k8s Deployment for the app and phpMyAdmin, a Windows Jenkins node for the publisher, and Data Sync and Delete History pointed at the copy.
- Ship the compose change (Phase 5) only after the prod upgrade, so CI never tests a newer engine than prod.

---

## Phase 1: Publisher Driver (Accruent/robotframework-historic-parser, branch `QE-7719`; AC1)

### Changes Required
**File:** `requirements.txt`
- [x] Replace `mysql-connector~=2.2.9` with `mysql-connector-python~=9.5`.

**File:** `robotframework_historic_parser/rfhistoricparser.py`
- [x] `:189-195` (`connect_to_mysql_db`): rename the `passwd=pwd` argument to `password=pwd`. No other change.

**File:** `test/db_test.py`
- [x] `:18`: the assertion expects `passwd=`; change it to `password=`. Tests that `@patch("mysql.connector.connect")` (`test/rfhistoricparser_test.py`) need no change, because the module name is the same.
- [x] Run the parser's test suite. Expected: it passes.

**File:** `version.py` (repo root; `setup.py` reads `version.VERSION`)
- [x] Bump `VERSION` from `0.2.2` to `0.3.0`.

### Steps
- [x] `pip install .` in a clean Python 3.14 environment. `pip list` shows `mysql-connector-python 9.5.x` and no `mysql-connector`.
- [x] Against local `mysql:8.4` (`docker run -d -p 3307:3306 -e MYSQL_ROOT_PASSWORD=password mysql:8.4 --character-set-server=latin1 --lower-case-table-names=1`), create a `caching_sha2_password` user and the `robothistoric` and project DBs from this repo's schema. Then run `rfhistoricparser` against a sample `output.xml` **twice**: the first login uses the full-auth (RSA, no TLS) path, the second uses the cached path.
  Expected: both runs insert an execution row and print no connector error.
- [x] Repeat against local `mysql:8.0` with a `mysql_native_password` user. Expected: it passes, so the new parser works with prod before the upgrade.
- [x] PR to `master`; the repo's CI (`run-tests.yml`, `codeql.yml`) passes; merge.
- [x] Publish the release-drafter draft as GitHub release `v0.3.0` on the merge commit: `gh release list -R Accruent/robotframework-historic-parser` shows `v0.3.0` as Latest.

### Success Criteria
- [x] The parser on `master` depends on `mysql-connector-python`, passes both local runs, and GitHub release `v0.3.0` exists.

---

## Phase 2: Rollout (Roomba image and Zoomba Setup; AC1, AC2)

Actual version installed: 9.7.0, which `~=9.5` allows. Build numbers and node results are in Jira.

### Steps
- [x] Run Roomba `docker-build.yml` via `workflow_dispatch` with a non-`latest` validation tag. In the built image, check:
  - `python -c "import mysql.connector as m; print(m.__version__)"` prints `9.5.x`.
  - `pip list` shows no `mysql-connector`.
  - The `rfhistoricparser` import check (`Dockerfile:151-153`) passes.
- [x] Publish `latest`: rerun the workflow with tag `latest` from `master`, or wait for the Saturday cron.
- [x] Run Data Sync once against prod (8.0, native) on the new image. Expected: SUCCESS, with its usual row counts.
- [x] Run a container-based RFHistoric-enabled pipeline. Expected: its execution row appears in the app.
- [x] Run Zoomba Setup on all Windows nodes. Then use `Run command on nodes` to run `python -c "import mysql.connector as m; print(m.__version__)"`.
  Expected: every node prints `9.5.x`. List any node that doesn't in Jira. (Actual: all 14 nodes in the 2026-12-30 Zoomba Setup run have 9.7.0 and no legacy package. Two other Windows nodes weren't in that run and are unverified; no enabled job publishes from Windows.)
- [x] ~~Run the next Windows RFHistoric publisher job.~~ N/A: a scan of all 2,019 IronGiant jobs (2026-12-29) found no enabled job publishing from a Windows node; all publish from AKS. Expected: its execution row appears in the app.

### Success Criteria
- [x] Image `latest` and all 14 Zoomba Setup nodes have `mysql-connector-python`, and publishing and Data Sync still work on prod 8.0.

---

## Phase 3: Backup, PITR Copy, Dry Run, Path Decision (Azure; AC3)

Run with `az`. Names come from Jira.

### Steps
- [x] Record the baseline in Jira:
  - `az mysql flexible-server show`.
  - `parameter show` for `sql_mode`, `character_set_server`, `collation_server`, `default_authentication_plugin`, `lower_case_table_names` and `require_secure_transport`.
  - `SELECT user,host,plugin FROM mysql.user` through the app pod.
- [x] `az mysql flexible-server backup create --backup-name qe7719-pre84-<date>`, then confirm it with `backup list`.
- [x] Restore a PITR copy (same subnet). If there's no room in the subnet, use the QE-7718 public-access fallback.
- [x] Upgrade the copy to 8.4 with target `Standard_D2ds_v4` and "Rollback to previous compute tier". Record the downtime. If the pre-check fails, record the reason and fix it on the copy first.
- [x] On the copy:
  - Reset `character_set_server=latin1` and `collation_server=latin1_swedish_ci` if they changed.
  - Record the full `az mysql flexible-server parameter list` names that contain `auth` or `native`. This answers which auth parameters Azure exposes on 8.4.
- [x] On the copy, move every account to sha2: `ALTER USER '<u>'@'<h>' IDENTIFIED WITH caching_sha2_password BY '<password>';`. The service accounts keep their current passwords. The other accounts get random passwords that are never stored (decided 2026-12-29). Per-account details are in Jira.
- [x] Smoke test the copy over the no-TLS path (2026-12-29: all pass; Windows publisher N/A, as no enabled job publishes from Windows; `/rf_full_data/dashboard` 500s on prod too because the schema doesn't exist, which is pre-existing; Data Sync full run skipped by decision, and the Data Sync account's sha2 login verified via a temp Jenkins job instead):
  - **App:** temp Deployment `rfhistoric-qe7719` with `SQLHOST` set to the copy. `/`, `/rf_full_data/dashboard` and one project dashboard return `200`, and Lead login works.
  - **phpMyAdmin:** logs in and browses `TB_EXECUTION`.
  - **Publisher, Windows:** runs `rfhistoricparser` twice.
  - **Publisher, container:** runs `rfhistoricparser` twice.
  - **Data Sync:** `source` is set to the copy's IP; reads without an auth error.
  - **Delete History:** dry run exits 0.
- [x] **Path B probe:** on the copy, put one account back on `mysql_native_password`, enable Azure's native-password parameter if one exists, and run the publisher on the old image tag (2.2.9). Record pass or fail. (Pass: Azure 8.4 has no such parameter, but the plugin is ACTIVE and a throwaway native user logged in.)
- [x] Apply the decision rule from Implementation Approach and record Path A or B in Jira. Delete the temp Deployments and the copy. (Path A, with Path B as fallback; temp Deployments deleted, and the copy is kept until the rollback rehearsal is done.)
- [x] **Rollback rehearsal:** (2026-12-29: restore 8.3 min, 8.0.46 with all 6 accounts native; app (MySQLdb) and mysql-connector-python 9.7.0 both connected; the Windows publisher is N/A; temp server and 8.4 copy deleted)
  - Restore `qe7719-pre84-<date>` to a second temp server and confirm it reports `8.0.x` with all accounts on `mysql_native_password`.
  - Point the temp app Deployment and a Windows publisher run at it. Expected: both connect with the new driver (`mysql-connector-python`).
  - Record the restore time in Jira, then delete the temp server.

### Success Criteria
- [x] The dry run completes, all sha2 smoke checks pass, and the chosen path is recorded.

---

## Phase 4: Production Upgrade and Account Migration (AC3, AC4)

### Steps
- [x] **Window: Wed 2026-12-30, 11:00-13:00 CST** (moved up to 10:00 CST by decision; quiet system) (same slot as the QE-7718 8.0 upgrade; ends before the 13:00 Data Sync). Post a notice with the dry-run downtime (~15 min, plus ~30 min for migration and smoke tests).
- [x] **Go/no-go gate (10:30 CST):** (GO 12-30 07:46 and 09:48: Data Sync #4941-4946 all SUCCESS, 35 publishes/20h from 32 projects, error log clean; this week's 3 newly failing jobs are unrelated) recent publisher builds (container), the 12-29 13:00/17:00 Data Sync runs and the server's error log show no connection or auth errors on 8.0 with the new driver. If anything fails, stop and move the window to 2027-01-04 or later.
- [x] Take a fresh on-demand backup (`qe7719-pre84-20261230`) just before the upgrade.
- [x] (10:00-10:16 CST, 16 min; now 8.4.9-azure, B2s, Ready) Upgrade prod to 8.4. The CLI has no rollback-compute-tier option, so scale to `Standard_D2ds_v4`, upgrade, and scale back to `Standard_B2s`, as in the dry run (~13.6 min). Reset `character_set_server` and `collation_server` to latin1 if they changed.
- [x] **Path A:** run the Phase 3 `ALTER USER` statements for every prod account.
  **Path B:** turn on the native-password parameter before or during the upgrade. Then, once Phase 2 is confirmed, run `ALTER USER` for every account and turn the parameter off.
- [x] The service accounts and the Data Sync account keep their current passwords; the Data Sync account is migrated by a temp Jenkins job, which is then deleted. The unused legacy account gets a random, unstored password. Per-account details are in Jira. Record in Jira which accounts got new passwords, never the values.
- [x] Verify the result (8.4.9, latin1/latin1_swedish_ci, lctn=1, sql_mode = baseline, all 6 accounts sha2, private IP unchanged; see Jira):
  - `az ... show` reports `8.4.x`.
  - Parameters are latin1, `lower_case_table_names=1`, and `sql_mode` matches the baseline.
  - Every row in `mysql.user` (excluding `mysql.*` and `azure*`) is `caching_sha2_password`.
  - Compare the private IP with the baseline; if it changed, update the Data Sync `source` default.
- [x] Prod smoke test, same six checks as Phase 3, with a real scheduled publisher run. (Data Sync #4948 SUCCESS, 47/47 projects; Campus Ellucian #401 published emscampus Execution_Id 601, 78 tests)

### Success Criteria
- [x] Prod is on 8.4 with the expected parameters, all accounts are sha2, and all six checks pass.

**Rollback reference (not needed; the upgrade succeeded).** The parser and the executor image stay as they are, because Phases 1-2 proved the new driver works on 8.0 with `mysql_native_password`.
  1. Restore `qe7719-pre84-<date>` to a new server (8.0, native accounts, pre-upgrade passwords). Results published after the backup are lost.
  2. Repoint the DNS alias used by the k8s app and phpMyAdmin to the new server, and update the Data Sync `source` default to its private IP.
  3. Revert any password recorded as changed in the Phase 4 password step to its old value in Vault, the k8s secret, and the Jenkins credentials.
  4. If the Phase 5 PR is already merged, revert it so local and CI go back to `mysql:8.0`.
  5. Re-run the six smoke checks.

---

## Phase 5: Compose to MySQL 8.4 (this repo, branch `QE-7719`; AC5)

### Changes Required
**File:** `docker-compose.yml`
- [x] `:6`: `image: mysql:8.4`
- [x] `:7`: remove `--default-authentication-plugin=mysql_native_password`. Keep the `sql-mode`, latin1, and `lower-case-table-names` flags unchanged. Entrypoint accounts then default to `caching_sha2_password`, matching prod.

**File:** `README.md`
- [x] Where the QE-7718 `down -v` note is, change the version reference to 8.4.

**File:** `.github/copilot-instructions.md`
- [x] `:99`: the Docker Compose table's `db` row says MySQL 8.0; change to 8.4.

**Confluence (unpublished drafts; the user reviews and publishes):**
- [x] "QE - Robot Framework Historic Overview" (3374121213): prod on 8.4.9 since 2026-12-30, accounts on `caching_sha2_password`, parser 0.3.0 on `mysql-connector-python`, 8.4 step complete.
- [x] "rfhistoric Documentation" (1336247055): replace the "Before the MySQL 8.4 upgrade" to-do with the completed state.

### Steps
- [x] `docker compose down -v; docker compose build rfhistoric; docker compose up -d`.
  Expected: the `db` logs show `Version: '8.4.` and `ready for connections`, with no `[ERROR]`.
- [x] `docker compose exec db mysql -uroot -ppassword -e "SELECT @@version, @@character_set_server, @@lower_case_table_names, @@sql_mode; SELECT user,plugin FROM mysql.user WHERE user IN ('root','username');"`
  Expected: `8.4.x | latin1 | 1`, no `ONLY_FULL_GROUP_BY`, and both users on `caching_sha2_password`.
- [x] `docker compose --profile test run --rm tests`. Expected: exit 0, with the same pass count as `master` (64 passed, 2 xfailed). Actual on 8.4.13: 67 passed, 0 xfailed (the suite on this branch has no xfail markers, so the planned counts were stale).
- [x] Manual: unauthenticated `/` returns `200`, `/rf_full_data/dashboard` renders, and phpMyAdmin at `http://localhost:8081` logs in as root.
- [x] `uvx ruff@0.17.8 check .; uvx ruff@0.17.8 format --check .`. Expected: pass.
- [x] Move the research and this plan to `archive/`, set `status: complete`, and commit: `chore(QE-7719): run local and CI MySQL on 8.4 with caching_sha2_password`.
- [x] Open the PR with the template filled in. The diff is compose, README and `.context`, so state in the PR that the pre-PR Copilot review isn't required.

### Success Criteria
- [x] `build-and-smoke` and `lint` pass on the PR.

---

## Testing Strategy
- Parser: local 8.4 sha2 (first and cached login) and local 8.0 native runs (Phase 1).
- App: the existing pytest suite on 8.4 in CI (Phase 5). There are no new tests, because there's no app code change.
- External connections: manual smoke tests on the copy and then prod (Phases 3-4).

## Review Focus
1. **First sha2 login without TLS:** `require_secure_transport` is OFF, so each driver's first login needs RSA key exchange. Phase 1 and Phase 3 run each connection twice to cover the first and cached paths.
2. **Nodes missed by Zoomba Setup:** an offline node keeps 2.2.9 and fails after the cutover. Phase 2 lists node versions.
3. **Silent publisher failure:** `connect_to_mysql_db` returns `None`, so an auth failure appears as an `AttributeError`. Read the publisher console during smoke tests, not just the Jenkins result.
4. **Upgrade parameter resets:** QE-7718 saw the charset reset to `UTF8MB4`. Check latin1, `sql_mode` and `lower_case_table_names` after both upgrades.
5. **Stale local volumes:** an 8.0 volume with native accounts. The README `down -v` note covers this.

## Risks
- **Deadline 2027-01-31,** with the holidays in between. The decision date for Path B is 2027-01-22.
- **Path B may not exist** on Azure 8.4. Phase 3 checks this.
- **`mysql-connector-python` on Alpine Python 3.14:** if no wheel exists, pip falls back to the pure-Python build. Phase 2's image check catches a failed install.
- **Account passwords:** `ALTER USER` needs each current password. A missing password means a reset, plus an update wherever that account is configured (Vault, the k8s secret, Jenkins credentials).
- **Irreversible:** rollback is a restore, which loses data published after the backup.

## External Dependencies
- Accruent/robotframework-historic-parser (gh user `neiljhowell`). Accruent-Hub/cloudops-qa-automation-framework-roomba (`docker-build.yml`, `Packages.py`).
- Jenkins IronGiant: Zoomba Setup, `Run command on nodes`, the Data Sync and Delete History pipelines, and RFHistoric-enabled jobs.
- `az` CLI and the portal on the prod server. `kubectl` on the RF Historic cluster. Vault for account passwords.
- Local Docker, and `uvx` for ruff `0.17.8`.

## References
- Research: `.context/domains/dependency-management/research/archive/2026-12-28-mysql-80-to-84-upgrade.md`
- QE-7718 plan: `.context/domains/dependency-management/plans/archive/2026-12-23-mysql-80-in-place-upgrade.md`
- QE-7716 research: `.context/domains/dependency-management/research/archive/2026-12-08-mysql-57-to-80-upgrade.md`
