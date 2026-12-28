---
date: 2026-12-23
author: Neil Howell
domain: dependency-management
jira: QE-7718
scope: "docker-compose.yml, robotframework_historic/app.py, tests/conftest.py, scripts/*.py, .github/workflows/pr-build.yml, Azure prod RF Historic MySQL server, cloudops-qa-azure-ansible-q8 k8s manifests"
status: complete
---

# Research: RF Historic Azure MySQL 5.7 to 8.0 In-Place Upgrade
## Jira: QE-7718 — QE Admin 2027 | Upgrade RF Historic Azure MySQL 5.7 to 8.0 (in place)

### Research Question
What do we need to know to fix QE-7718: upgrade the prod RF Historic Azure MySQL server from 5.7 to 8.0 in place, and move `docker-compose.yml` to `mysql:8.0`?

### Summary
QE-7716 ([2026-12-08-mysql-57-to-80-upgrade.md](archive/2026-12-08-mysql-57-to-80-upgrade.md)) already covers the touchpoints, the client inventory, the local 8.0 test results, and the Azure upgrade path. This doc checks that research against the code and server as of 2026-12-23. Nothing material has changed. The server is still 5.7.44, Burstable B2s, with the same `sql_mode`, latin1 charset, and `mysql_native_password` default auth. The repo still pins `mysql:5.7` with `NO_AUTO_CREATE_USER` in `docker-compose.yml:6-7`. Only `app.py` line numbers have moved, because of the QE-7725 ruff reformat. No on-demand backup exists yet. The k8s manifests in `cloudops-qa-azure-ansible-q8` reach the server by DNS alias, and the in-place upgrade keeps that name.

---

### Detailed Findings

#### 1. Ticket Scope and Acceptance Criteria (Jira)
- Context: 5.7 standard support ended 2026-09-30. Extended support has billed about $42/month since 2026-10. QE-7716 showed locally that the app passes on 8.0, an in-place volume upgrade keeps all data, and publisher `mysql-connector` 2.2.9 connects while the server default auth stays `mysql_native_password`.
- Scope: the prod Azure server, plus `docker-compose.yml` (`mysql:8.0`, remove `NO_AUTO_CREATE_USER` from `sql-mode`). LOE ~1.5 days.
- AC:
  1. Take an on-demand backup, restore a PITR copy, and pass the portal **Validate** check on the copy.
  2. Dry-run the upgrade on the copy and record the downtime. Smoke test the app, the publisher, the Roomba delete and sync jobs, and phpMyAdmin.
  3. Upgrade prod outside Jenkins publish hours. Confirm the version is 8.0, `character_set_server` is latin1, and default auth is `mysql_native_password`.
  4. Update `docker-compose.yml` to `mysql:8.0` and confirm CI passes.
  5. Confirm the Extended Support charge stops on the next billing cycle.

#### 2. Live Azure Server (az CLI, 2026-12-23, read-only)
Names and addresses are kept out of this public repo; see the Jira ticket.
- Flexible Server, version `5.7` / `5.7.44`, `Standard_B2s` Burstable, state `Ready`.
- Backups: 12-day retention, geo-redundant enabled. No on-demand backups listed (`backup list` returns only automatic backups).
- Custom maintenance window: Sunday (`dayOfWeek` 0), 08:00 UTC.
- Parameters:
  - `sql_mode` = `ERROR_FOR_DIVISION_BY_ZERO,NO_AUTO_CREATE_USER,NO_ZERO_DATE,NO_ZERO_IN_DATE,STRICT_TRANS_TABLES`. Same as on 2026-12-08: no `ONLY_FULL_GROUP_BY`, and includes `NO_AUTO_CREATE_USER`.
  - `character_set_server` = `LATIN1`, `collation_server` = `LATIN1_SWEDISH_CI`.
  - `default_authentication_plugin` = `mysql_native_password`.
  - `lower_case_table_names` = `1`. `require_secure_transport` = `OFF`.

#### 3. Local Compose and CI
- `docker-compose.yml:6`: `image: mysql:5.7`.
- `docker-compose.yml:7`: `--sql-mode="STRICT_TRANS_TABLES,NO_ZERO_IN_DATE,NO_ZERO_DATE,ERROR_FOR_DIVISION_BY_ZERO,NO_AUTO_CREATE_USER,NO_ENGINE_SUBSTITUTION"`. MySQL 8.0 fails to start with `NO_AUTO_CREATE_USER`.
- The compose file sets no charset, collation, `lower_case_table_names`, or auth options. The local DB therefore differs from prod on charset and table-name case.
- `.github/workflows/pr-build.yml`:
  - `:36` builds the app image, and `:39` runs `docker compose up -d`.
  - `:43-44` waits for MySQL init with `curl --retry 30 --retry-delay 2`, up to about 60 seconds.
  - `:58` runs `docker compose --profile test run --rm tests`, `:62` prints logs, and `:66` runs `down -v`.
  - CI always starts from a fresh volume and uses the image pinned at `docker-compose.yml:6`.

#### 4. App SQL Dependent on `sql_mode` (current line numbers)
- `app.py:225`, `:230`, `:235` (`dashboard`): `select execution_X, ROUND(MIN(...)), ROUND(AVG(...)), ROUND(MAX(...)) from TB_EXECUTION order by execution_id desc;`. Each mixes an aggregate and a non-aggregate column with no `GROUP BY`, so it raises error 1140 under `ONLY_FULL_GROUP_BY`.
- `app.py:215` is fully aggregated. `app.py:210` uses a derived table with `ORDER BY ... LIMIT`.
- `app.py:595-601` sets the `MYSQL_*` connection keys and the inert `auth_plugin` key (see QE-7716 §3).
- `tests/conftest.py:20-21` opens the raw connection, and `:72` holds the inert `auth_plugin` key.
- `charset='utf8'` in the scripts: `scripts/migrate_qe7360.py:57`, `rollback_qe7360.py:39`, `migrate_qe7617.py:49`.

#### 5. Kubernetes Clients (cloudops-qa-azure-ansible-q8, `sub_qa_automation/deployments/`)
- `rfhistoric.yaml`: Deployment `rfhistoric-depl`, namespace `legion-historic`, image `rfhistoric:latest`, `imagePullPolicy: Always`.
  - Env: `SQLHOST` = the server's DNS alias, `PORT` 3306, `USERNAME` = app service account, `PASSWORD` from secret `azure-secret-fs` key `historicMySQLPassword`.
  - Fronted by a ClusterIP Service on port 5011 and an nginx Ingress.
- `historic-phpmyadmin.yaml`: phpMyAdmin (unpinned image) uses the same alias and secret key.
- `ozhistoric.yaml`: OWASP ZAP historic. It uses the same alias but is out of scope (QE-7716 scope decision).
- The in-place upgrade keeps the server name, so none of these manifests reference the MySQL version.

#### 6. Jenkins and Out-of-Repo Clients (from QE-7716 §9, not re-verified)
- Publisher `robotframework-historic-parser` uses `mysql-connector~=2.2.9` with no auth options. Zoomba Setup installs it on the Windows nodes.
- Delete History Pipeline (`RFHistoric_Delete_History.py`) uses `pymysql` over TLS. It runs monthly (`H 6 1 * *`) on `robot_docker_small` and defaults to a dry run.
- Data Sync (`RFHistoric_Data_Sync.py`) reads with `mysql.connector` (which distribution is unknown) and writes to MSSQL with `pyodbc`.
- Both pipelines live in the Roomba repo under `Roomba/Projects/Metrics/RFHistoric/` (branch `QE-7672`).

#### 6a. Follow-up Checks (2026-12-23, read-only)
- **Azure Policy:** the resource group inherits three assignments: Adaptive network hardening, AKS pod security restricted, and Azure Security Benchmark. All three are `DoNotEnforce`, so none has a Modify effect that could block the version update.
- **Data Sync driver** (Roomba `origin/QE-7672`):
  - `RFHistoric_data_sync_pipeline.groovy` runs on agent label `robot_docker_small`, container `robot-docker`, with no install step.
  - `RFHistoric_Data_Sync.py:147` calls `mysql.connector.connect(user, password, host, database)` with no auth or ssl options. `Meridian_Data_Sync.py:65` makes the same call.
  - The pipeline's `source` parameter defaults to the server's **private IP**, not its DNS alias. It connects with a different account from the app's service account.
  - Neither Roomba nor `cloudops-qa-azure-ansible-q8` pins `mysql-connector`/`mysql-connector-python`, and the last `RFHistoric Data Sync` console logs no install. The driver therefore comes from the `robot-docker` image, and its version is still unknown.
- **Jenkins activity** (IronGiant, completion times of the last ≤60 builds per job over 28 days, all jobs):
  - By day: Sat 1,413, Mon 864, Tue 716, Wed 564, Fri 351, Thu 236, Sun 80.
  - By UTC hour: busiest 14:00-19:00 (peak 15:00, 383). Quietest 04:00-09:00 (70-120 per hour).
  - The Sunday 08:00 UTC maintenance window falls in the quietest day and hour band.
  - This counts all jobs, not only RF Historic publishers.
  - RF Historic-related jobs: the `* - RFHistoric Enabled (GitHub)` pipelines, `RFHistoric Data Sync`, `Lucernex Jira Test Execution Data Sync`, and `QE RFhistoric - Delete History Pipeline`.

#### 6b. Access and Network Follow-up (2026-12-23, read-only)
- **Operator role:** `ACC-Contributor-Without-Network` at subscription scope. It grants `*` except the `Microsoft.Authorization` write and delete actions and the VNet, subnet, route table, public IP and peering write and delete actions.
  - Server upgrade, on-demand backup, PITR restore, firewall rules and k8s work are all allowed.
  - `subnets/join/action` and the private DNS zone join are not excluded.
- **Server network:** VNet-integrated, `publicNetworkAccess: Disabled`.
  - Delegated subnet `qa-rfhistoricmysql` in `qa_automation_eastus_vnet` is `10.196.174.0/29`: 3 usable IPs after Azure's 5 reserved, and the server uses 1.
  - The server has its own private DNS zone in the network RG.
- **Other subnets:** no other subnet is delegated to `Microsoft.DBforMySQL/flexibleServers`, and prod is the only flexible server in the subscription. Delegating another subnet needs `subnets/write`, which the role excludes.
- **Implication:** a PITR copy in the same subnet should fit, leaving 1 spare IP. If it doesn't, the DevOps-free fallback is to restore the copy with public access, behind firewall rules for the operator's IP and the AKS and Jenkins egress IPs only. Azure supports this: `az mysql flexible-server restore --public-access Enabled` (CLI help, 2026-12-23). An in-region restore inherits the source's subnet and private DNS zone.

#### 7. Azure Upgrade Mechanics (Microsoft Learn, via QE-7716 §12)
- The upgrade is in place and irreversible. Rollback means restoring the on-demand backup taken before the upgrade.
- Burstable SKUs move to General Purpose for the duration of the upgrade.
- Portal Validate is available. `NO_AUTO_CREATE_USER` warnings on `mysql.az_*` procedures can be ignored.
- An Azure Policy with Modify effect can block the version update (`UpdateServerVersionTogetherWithOtherPropertiesNotAllowed`).
- 8.0 standard support ends 2027-01-31. Extended support billing for 8.0 starts 2027-02-01.

---

### Code References
- `docker-compose.yml:6` — `image: mysql:5.7`
- `docker-compose.yml:7` — `--sql-mode` including `NO_AUTO_CREATE_USER`
- `robotframework_historic/app.py:210-215` — dashboard pie aggregates
- `robotframework_historic/app.py:225-235` — non-aggregated column without `GROUP BY` (min/avg/max)
- `robotframework_historic/app.py:595-601` — connection config and inert `auth_plugin`
- `tests/conftest.py:20-21,72` — test connection config
- `scripts/migrate_qe7360.py:57`, `scripts/rollback_qe7360.py:39`, `scripts/migrate_qe7617.py:49` — `charset='utf8'`
- `.github/workflows/pr-build.yml:36-66` — CI compose build, wait, test, teardown
- `cloudops-qa-azure-ansible-q8: sub_qa_automation/deployments/rfhistoric.yaml` — app deployment DB env
- `cloudops-qa-azure-ansible-q8: sub_qa_automation/deployments/historic-phpmyadmin.yaml` — phpMyAdmin DB env

### Architecture Patterns
- One server hosts `robothistoric`, `accounts`, and one database per project with identical `TB_*` tables.
- Every client reaches the server by hostname or DNS alias. No client config pins a server version.
- Local and CI share one compose file. The DB image pin and `sql-mode` live only in `docker-compose.yml`.

### Constraints Discovered
- `NO_AUTO_CREATE_USER` must leave the local `sql-mode` before an 8.0 container can start.
- The dashboard queries require `ONLY_FULL_GROUP_BY` to stay off, both in prod after the upgrade and locally.
- Publisher 2.2.9 requires the server default auth `mysql_native_password` (QE-7716 §11).
- Rollback is a restore, which loses results published after the backup.
- No on-demand backup exists yet.

### Potential Approaches
- Azure: follow the ticket's order. Take an on-demand backup, restore a PITR copy, run Validate, dry-run the upgrade on the copy, smoke test, upgrade prod, then verify the parameters.
- Smoke testing the copy: the k8s app reads `SQLHOST` from its manifest, so pointing a test client at the copy means either a local app run with `SQLHOST` overridden or a temporary deployment.
- Compose:
  - Change `:6` to `mysql:8.0` (or a pinned `8.0.x`) and remove `NO_AUTO_CREATE_USER` from `:7`.
  - Optionally add the prod-matching flags QE-7716 §11 used: latin1, `lower_case_table_names=1`, and `--default-authentication-plugin=mysql_native_password`.
- Billing: check the `Extended Support vCore` meter in Cost Management for the cycle after the upgrade.

### Open Questions
- How long the upgrade takes for about 8.2 GB across 91 schemas. Only the dry run on the copy can measure it.
- Answered (§6a): Jenkins activity is lowest on Sunday and between 04:00 and 09:00 UTC. The Sunday 08:00 UTC window falls inside that low band.
- Answered (§6a): no Azure Policy assignment with Modify effect applies to the resource group (all three are `DoNotEnforce`).
- Which `mysql.connector` distribution and version the `robot-docker` image ships. It isn't pinned in any repo, and confirming it needs a probe run on a `robot_docker_small` executor.
- Whether the server's private IP stays the same through the upgrade. The data sync connects by IP rather than by DNS alias.
- Whether the upgrade preserves `sql_mode` (minus `NO_AUTO_CREATE_USER`) and `character_set_server`. Check both after the dry run.
