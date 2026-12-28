---
date: 2026-12-23
author: Neil Howell
domain: dependency-management
jira: QE-7718
research: .context/domains/dependency-management/research/2026-12-23-mysql-80-in-place-upgrade.md
status: ready
phases: 4
---

# QE-7718: RF Historic Azure MySQL 5.7 to 8.0 In-Place Upgrade — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan phase by phase. Steps use checkbox (`- [ ]`) syntax for tracking. Phases 2-3 are operator-run Azure work; record evidence in the Jira ticket, not in this public repo.

## Overview
Move local and CI to `mysql:8.0` with flags that match prod. Then rehearse the Azure in-place upgrade on a PITR copy, upgrade prod during a quiet Jenkins window, and confirm prod is on a version under standard support, which ends the Extended Support charge. No app code changes, so no release.

---

## Current State Analysis

*(Full details in the research artifact.)*

- Prod: Flexible Server `5.7.44`, `Standard_B2s`. `sql_mode` has no `ONLY_FULL_GROUP_BY` and includes `NO_AUTO_CREATE_USER`. Settings are `character_set_server=LATIN1`, `default_authentication_plugin=mysql_native_password` and `lower_case_table_names=1`. Backups keep 12 days, geo-redundant. No on-demand backup exists.
- `docker-compose.yml:6` is `image: mysql:5.7`. `:7` sets `--sql-mode` with `NO_AUTO_CREATE_USER`, which makes 8.0 fail to start. No charset, case or auth flags are set.
- `robotframework_historic/app.py:225,230,235` (`dashboard`) mix aggregate and plain columns without `GROUP BY`. They need `ONLY_FULL_GROUP_BY` off.
- CI (`.github/workflows/pr-build.yml:36-66`) builds the app, runs `docker compose up -d`, curls for up to about 60 s, runs `--profile test run --rm tests`, then `down -v`. CI always starts from a fresh volume.
- Clients:
  - k8s `rfhistoric-depl` and phpMyAdmin connect by DNS alias (`cloudops-qa-azure-ansible-q8`).
  - The publisher uses `mysql-connector` 2.2.9 and needs `mysql_native_password`.
  - Roomba Delete History uses `pymysql` over TLS.
  - Roomba Data Sync connects by **private IP**, with a `mysql.connector` version that is unknown.

- Access (checked 2026-12-23, read-only): the operator has the custom role `ACC-Contributor-Without-Network` at subscription scope. It grants `*` except the `Microsoft.Authorization` write and delete actions and the network write and delete actions (VNet, subnet, route table, public IP and similar). The upgrade, the backup and the restore are allowed. `subnets/join/action` and the private DNS zone join are not excluded. DevOps is not required unless the subnet is out of room.
- Network: VNet-integrated (`publicNetworkAccess: Disabled`). The delegated subnet `qa-rfhistoricmysql` is a `/29` with 3 usable IPs, and prod uses 1. The PITR copy needs 1 more, restored into the same subnet and private DNS zone.

## Desired End State

- Prod reports `8.0.x`. `character_set_server` is `latin1`, `default_authentication_plugin` is `mysql_native_password`, and `sql_mode` still has no `ONLY_FULL_GROUP_BY`.
- The app, publisher, Roomba delete and sync jobs, and phpMyAdmin all work against prod.
- `docker-compose.yml` runs `mysql:8.0` with prod-matching flags, and the `build-and-smoke` and `lint` checks pass on the PR.
- Prod is on a version under standard support, so the 5.7 Extended Support charge no longer applies.

## What We're NOT Doing

- No 8.0 → 8.4 upgrade (see Risks: 8.0 Extended Support starts 2027-02-01). That needs a follow-up ticket.
- No change to the dashboard SQL, the connection config, or the scripts' `charset='utf8'`.
- No k8s manifest changes, because the in-place upgrade keeps the server name.
- No version bump or release, because the app image doesn't change.
- No OWASP ZAP historic (`ozhistoric.yaml`) testing (QE-7716 scope decision).

---

## Implementation Approach

**Compose approaches considered (decided 2026-12-23):**
1. Minimal: change the image to `mysql:8.0` and drop `NO_AUTO_CREATE_USER`. Smallest diff, but local still differs from prod on charset and table-name case. Rejected.
2. **Prod-matching flags with a floating `mysql:8.0` tag (chosen).** This adds latin1, `lower_case_table_names=1` and `mysql_native_password`, the QE-7716 local test settings, so CI catches prod-only behavior. Existing local volumes need `down -v`, because `lower_case_table_names` only applies at initialization.
3. A pinned `8.0.x` patch: reproducible, but the pin needs manual bumps, and Azure picks the server minor version anyway. Rejected.

**My calls (correct me if wrong):**
- Smoke test the PITR copy through a temporary k8s Deployment that sets `SQLHOST` to the copy's FQDN. The copy is probably reachable only privately. Delete the Deployment afterwards.
- Run the publisher smoke test from a Jenkins Windows node (`mysql-connector` 2.2.9 installed by Zoomba Setup), pointed at the copy.
- Take the prod upgrade window as a late afternoon or evening (US Central) in the week of 2026-12-28 (changed 2026-12-23; originally Sunday 04:00-09:00 UTC). Pause the RF Historic publisher jobs only if any are scheduled in that window.
- Delete the PITR copy once the dry run is done (decided 2026-12-23; it was deleted at the end of Phase 2). Keep the on-demand backup until it expires.
- Ship the compose change (Phase 1) only after the prod upgrade (Phase 3). That way local and CI never test a newer engine than prod, and a failed upgrade doesn't leave `master` ahead of prod.

---

## Phase 1: Compose to MySQL 8.0 (branch `QE-7718`, PR opened after Phase 3)

### Changes Required

**File:** `docker-compose.yml`
- [x] `:6`: `image: mysql:8.0`
- [x] `:7`: replace the `command:` with:
  `--sql-mode="STRICT_TRANS_TABLES,NO_ZERO_IN_DATE,NO_ZERO_DATE,ERROR_FOR_DIVISION_BY_ZERO,NO_ENGINE_SUBSTITUTION" --character-set-server=latin1 --collation-server=latin1_swedish_ci --lower-case-table-names=1 --default-authentication-plugin=mysql_native_password`
  The existing modes stay unchanged except that `NO_AUTO_CREATE_USER` is removed. Don't add `ONLY_FULL_GROUP_BY`.

**File:** `README.md`
- [x] Wherever local Docker setup is described, add one line: after this change, run `docker compose down -v` once, because an existing 5.7 volume or a changed `lower_case_table_names` won't start.

### Steps
- [x] `docker compose down -v; docker compose build rfhistoric; docker compose up -d`
  Expected: `docker compose logs db` shows `ready for connections` and `Version: '8.0.`, with no `[ERROR]`.
- [x] `docker compose exec db mysql -uroot -ppassword -e "SELECT @@version, @@character_set_server, @@lower_case_table_names, @@default_authentication_plugin, @@sql_mode;"`
  Expected: `8.0.x | latin1 | 1 | mysql_native_password`, and `sql_mode` contains no `ONLY_FULL_GROUP_BY` or `NO_AUTO_CREATE_USER`.
- [x] `docker compose --profile test run --rm tests`
  Expected: exit 0, with the same pass count as `master` on 5.7.
- [x] `uvx ruff@0.17.8 check .; uvx ruff@0.17.8 format --check .`
  Expected: pass (no Python changes).
- [x] Commit: `chore(QE-7718): run local and CI MySQL on 8.0 with prod-matching flags`

### Success Criteria

#### Automated Verification
- [x] The local test suite passes on 8.0 (above).
- [x] On the PR, `build-and-smoke` and `lint` pass (AC4). The curl wait at `pr-build.yml:43-44` (about 60 s) is enough for 8.0 initialization. If it times out, raise `--retry` in the same PR.

#### Manual Verification
- [x] Unauthenticated, `(Invoke-WebRequest http://localhost:5001/).StatusCode` returns `200`.
- [x] `/rf_full_data/dashboard` renders its min/avg/max values without a 500. These are the `ONLY_FULL_GROUP_BY`-sensitive queries.
- [x] `http://localhost:8081` phpMyAdmin logs in as root.
- [x] Tear down: `docker compose --profile test down -v`.

---

## Phase 2: Backup, PITR Copy, Validate, and Dry Run (Azure; AC1, AC2)

Run with `az` from an authenticated shell. Server, resource group and copy names come from the Jira ticket, not this repo.

### Steps
- [x] Record the baseline in Jira:
  - `az mysql flexible-server show` (version, SKU, private IP).
  - `az mysql flexible-server parameter show` for `sql_mode`, `character_set_server`, `collation_server`, `default_authentication_plugin` and `lower_case_table_names`.
- [x] Take the on-demand backup: `az mysql flexible-server backup create --backup-name qe7718-pre80-<date>`. Confirm it with `backup list`.
- [x] Restore a PITR copy from that point in time: `az mysql flexible-server restore --source-server <prod> --name <copy> --restore-time <ts>`.
  Expected: the copy is `Ready` and on version `5.7`. A same-region restore inherits prod's subnet and private DNS zone, so don't pass `--subnet` or `--private-dns-zone`.
  **If the restore fails for lack of subnet addresses (no DevOps):** restore the copy with `--public-access Enabled` (a documented `az mysql flexible-server restore` option). Add firewall rules for only the operator's public IP and the AKS and Jenkins node egress IPs. Smoke test the app by running local Docker `rfhistoric` with `SQLHOST` set to the copy's FQDN, in place of the temp k8s Deployment. Delete the copy as soon as the smoke tests pass.
- [x] Portal → copy → Upgrade → **Validate**.
  Expected: passes. `NO_AUTO_CREATE_USER` warnings on `mysql.az_*` procedures can be ignored. Anything else is a **blocker**: stop and record it in Jira.
- [x] Upgrade the copy to 8.0. Record the start time, end time and total downtime in Jira.
- [x] On the copy, rerun the parameter checks from the baseline step.
  Expected: `latin1`, `mysql_native_password`, `lower_case_table_names=1`, and `sql_mode` matches the baseline minus `NO_AUTO_CREATE_USER`. Note whether the private IP changed.
- [x] Smoke test the copy (AC2):
  - **App:** apply a temporary copy of `rfhistoric.yaml` named `rfhistoric-qe7718` with `SQLHOST` set to the copy. Port-forward and confirm that `/`, `/rf_full_data/dashboard` and one project dashboard return `200`. Then log in as Lead and log out. Delete the Deployment.
  - **Publisher:** from a Windows Jenkins node, run the `rfhistoricparser` publisher with its SQL host option set to the copy (check the exact flag with `rfhistoricparser --help`) against a sample `output.xml`. Expected: the new execution row is visible in the app or phpMyAdmin.
  - **Roomba Delete History:** run the pipeline in dry-run mode with the host set to the copy. Expected: it lists candidates and exits 0.
  - **Roomba Data Sync:** run it with `source` set to the copy's IP. Expected: it reads from MySQL without an auth or plugin error. Record the `mysql.connector` version from the console, or add a probe `python -c "import mysql.connector as m; print(m.__version__)"` step.
  - **phpMyAdmin:** point it at the copy (port-forward, or a temp deployment) and confirm it logs in and browses `TB_EXECUTION`.

### Success Criteria
- [x] Validate passes, the dry run completes, and the downtime is recorded.
- [x] All five smoke checks pass on the 8.0 copy. Any failure is a blocker for Phase 3.

---

## Phase 3: Production Upgrade (AC3)

### Steps
- [x] Schedule the upgrade (done 2026-12-28 11:00-13:00 CST). Avoid the Data Sync runs at 13:00 and 17:00. If the backup is more than a day old, take a fresh one first. Post a notice to the QE channel with the expected downtime from the Phase 2 dry run.
- [x] Confirm that the Phase 2 on-demand backup is still listed. If more than a day has passed since it was taken, take a fresh one. (Fresh backup qe7718-pre80-20261228, 16:08 UTC.)
- [x] Remove `NO_AUTO_CREATE_USER` from prod `sql_mode` (`az mysql flexible-server parameter set -n sql_mode --value "ERROR_FOR_DIVISION_BY_ZERO,NO_ZERO_DATE,NO_ZERO_IN_DATE,STRICT_TRANS_TABLES"`). The upgrade pre-check fails with `ServerVersionUpgradeConditionCheckFailed` otherwise (seen on the copy 2026-12-23). The change is dynamic, with no restart.
- [x] Portal → prod → Upgrade → 8.0, target `Standard_D2ds_v4`, Upgrade Success Behavior **Rollback to previous compute tier**. The portal has no separate Validate button.
- [x] Confirm prod is back on `Standard_B2s`. (It went back automatically.) A failed attempt leaves the server on `D2ds_v4`; if that happens, scale it back with `az mysql flexible-server update --tier Burstable --sku-name Standard_B2s`.
- [x] Reset the charset immediately: the upgrade changes `character_set_server` to `UTF8MB4` (seen on the copy). Run `parameter set -n character_set_server --value latin1` and `-n collation_server --value latin1_swedish_ci`, both dynamic.
- [x] Verify the result:
  - `az mysql flexible-server show` reports `8.0.x`.
  - The parameter checks give `character_set_server=latin1`, `default_authentication_plugin=mysql_native_password`, and `sql_mode` with no `ONLY_FULL_GROUP_BY`.
  - Compare the private IP with the baseline. If it changed, update the Roomba Data Sync `source` default before its next run.
- [x] Prod smoke test (2026-12-28: app pages 200, Lead login OK, phpMyAdmin shows 8.0.46-azure/latin1, Data Sync #4935 47/47, Delete History #12 dry run SUCCESS; publisher: Campus Ellucian #397 wrote execution 597 to emscampus at 17:45 UTC):
  - The deployed app's `/` and dashboard return `200`.
  - phpMyAdmin logs in.
  - The next scheduled RF Historic publisher run succeeds.
  - Manually run Data Sync once.
  - Delete History runs on its monthly schedule (`H 6 1 * *`). Run it once now in dry-run mode.
- [x] Delete the PITR copy and the temp k8s Deployment, then confirm both are gone. (Done early, at the end of Phase 2. The copy couldn't serve as a rollback because it was already on 8.0. Rollback is backup `qe7718-pre80-20261223`.)
- [x] Open the Phase 1 PR. Run the pre-PR Copilot review only if the diff touches `robotframework_historic/`, `scripts/` or `.github/workflows/`; a compose and README diff doesn't need it, so state that in the PR. Fill in the PR template.

### Success Criteria
- [x] Prod is 8.0 with the expected parameters, and all clients pass the smoke tests.
- [x] Rollback, if needed: restore the on-demand backup to a new server, then repoint the DNS alias and Data Sync IP. Results published after the backup are lost. (Not needed: every smoke test passed.)

---

## Phase 4: Extended Support Eligibility (AC5)

Azure bills Extended Support only while a server runs a version past standard support. Prod is now on 8.0, whose standard support runs to 2027-01-31, so the 5.7 Extended Support charge stops at the upgrade. This is checked today from the server version. We don't wait for a billing cycle.

### Steps
- [x] `az mysql flexible-server show -g qa-automation-k8-rg -n qa-rfhistoric-mysql --query version` returns `8.0.21` (engine `8.0.46-azure`). Recorded in Jira.

### Success Criteria
- [x] Prod is on a version under standard support, so it isn't eligible for Extended Support. The 8.0 Extended Support charge starting 2027-02-01 needs an 8.4 follow-up ticket (see Risks); it hadn't been raised as of 2026-12-28.

---

## Testing Strategy
- No new pytest tests. The existing suite running in CI on 8.0 is the regression net, and it already covers the dashboard (`tests/test_smoke.py`).
- External clients can only be tested manually against the copy and then prod (Phases 2-3).

## Review Focus
1. **`ONLY_FULL_GROUP_BY` creeping in:** the prod upgrade or a new compose `sql-mode` could enable it and break the dashboard (`app.py:225-235`). Check it in the Phase 1 and Phase 3 parameter checks.
2. **Old publishers on auth:** `mysql-connector` 2.2.9 fails if the default auth becomes `caching_sha2_password`. Check it with the publisher smoke tests on the copy and on prod.
3. **Data Sync by IP:** if the private IP changes, the sync fails silently on its next run. Compare the IP in Phase 3.
4. **Stale local volumes:** developers with a 5.7 `db_data` volume see the container fail to start. The README note covers this.
5. **CI initialization timing:** 8.0's first start is slower than 5.7's. Watch the curl wait in `pr-build.yml:43-44`.

## Risks
- **8.0 Extended Support starts 2027-02-01.** AC5's charge stops for about one cycle, then returns at the 8.0 rate unless an 8.4 upgrade follows. Raise a follow-up ticket for 8.4.
- **Subnet capacity:** the `/29` leaves one spare IP after the copy. If it's full, the fallback is a public-access copy behind tight firewall rules. That copy exposes prod data briefly, so delete it immediately. No identified path needs DevOps.
- **Irreversible:** rollback is a restore, and data published after the backup is lost. Mitigated by the quiet window and a fresh backup.
- **Downtime is unknown** until the dry run. B2s moves to General Purpose for the duration of the upgrade.
- **The Data Sync driver version is unknown.** If it's an old connector, it may need `auth_plugin`. The copy smoke test catches this before prod.

## External Dependencies
- `az` CLI with rights on the server and resource group, the Azure portal (Validate and Upgrade), and Cost Management access.
- `kubectl` on the `legion-historic` namespace. Jenkins (IronGiant) Windows node and `robot_docker_small` executors. Roomba branch `QE-7672` pipelines.
- Docker and docker compose locally, and `uvx` for ruff `0.17.8`.

## References
- Research: `.context/domains/dependency-management/research/2026-12-23-mysql-80-in-place-upgrade.md`
- Prior research: `.context/domains/dependency-management/research/archive/2026-12-08-mysql-57-to-80-upgrade.md` (QE-7716)
- k8s: `cloudops-qa-azure-ansible-q8/sub_qa_automation/deployments/rfhistoric.yaml`, `historic-phpmyadmin.yaml`
