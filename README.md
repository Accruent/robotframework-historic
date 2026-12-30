# robotframework-historic

Robotframework-historic is a free, custom html report which provides historical robotframework execution results by storing execution results info in MySQL database and generate's html reports (charts / statistics) from database using Flask.

> MYSQL + Flask + Robotframework

[![CodeQL](https://github.com/Accruent/robotframework-historic/actions/workflows/codeql.yml/badge.svg)](https://github.com/Accruent/robotframework-historic/actions/workflows/codeql.yml)
![PyPI version](https://badge.fury.io/py/robotframework-historic.svg)
[![Downloads](https://pepy.tech/badge/robotframework-historic)](https://pepy.tech/project/robotframework-historic)
![PRs Welcome](https://img.shields.io/badge/PRs-welcome-brightgreen.svg?style=flat-square)
![Maintenance](https://img.shields.io/badge/Maintained%3F-yes-green.svg)
![Open Source Love png1](https://badges.frapsoft.com/os/v1/open-source.png?v=103)
[![HitCount](http://hits.dwyl.io/adiralashiva8/robotframework-historic.svg)](http://hits.dwyl.io/adiralashiva8/robotframework-historic)

---

## Robotframework Historic Overview

 > <img src="https://i.ibb.co/KX1bmXs/Dashboard1.png" alt="Overview">

---

## Features

- Support Historic Results
- Visualization of executions
- Search Historical test records by name / status / execution id
- Local hosted (meets privacy concerns)
- Flakiness
- Compare executions
- Generate Robotframework-metrics report
- Custom comments on failures (supports html tags)
- Export results (Excel, CSV, Print, Copy)

---

## Why Robotframework-Historic

- It is free
- Made by QA
- Can customize as per requirements
- No code changes required

---

## How it Works:

- Get execution details by __parsing__ output.xml or using __listener__
- Store execution results in local / remote hosted __MySQL__ database
- Generate html report using __Flask__

  > <img src="https://i.ibb.co/PzVNGfN/robotframework-historic-overview.png" alt="robotframework-historic-overview">

---

## Requirements

 - Python 3.11 or above
 - MySQL DB

---

## Installation

 - __Step 1:__ Download and Install MySQL Server - [guide](https://bit.ly/2GrUUZ9)

 - __Step 2:__ Install robotframework-historic

    > Case 1: Using pip
    ```
    pip install robotframework-historic==0.1.6
    ```

    > Case 2: Using setup.py (root)
    ```
    python setup.py install
    ```

    > Case 3: Using git (latest changes)
    ```
    pip install git+https://github.com/adiralashiva8/robotframework-historic
    ```

 - __Step 3:__ Create *rfhistoric* default user with permissions - [guide](https://bit.ly/2PIOTfI)

 - __Step 4:__ Create *robothistoric.tb_project* table - [guide](https://bit.ly/2Tv2tV5)

 - __Step 5:__ Install robotframework-historic-parser
    ```
    pip install robotframework-historic-parser==0.1.4
    ```

 - __Step 6:__ Install robotframework-historic-listener
    ```
    pip install robotframework-historic-listener==0.1.4
    ```

   > _Note:_ Above all actions are one time activities

   ### Help / Know More

   To know more on available command refer help
   ```
   rfhistoric --help
   rfhistoricparser --help
   ```

---

## Release and rollback

See [docs/RELEASE.md](docs/RELEASE.md) for the release steps, post-release smoke check, rollback and dependency update cadence.

---

## System info and MySQL support dates

The home page footer shows the running version, the build commit (linked to GitHub), the build date and when the app started, in US/Central time. Images published by the `build-and-publish` workflow are stamped with `GIT_COMMIT` and `BUILD_DATE`. Local or unstamped builds show `build dev` and `built unknown`.

When the MySQL server needs attention, the footer also shows a `maintenance due` badge. It doesn't show any MySQL details to non-Leads.

Leads see a **System Info** button that opens `/system`. That page shows the build, MySQL version and support status, the support end date and its source, the last result received, the project count, the database sizes and the Python, Flask and flask-mysqldb versions. Any item that can't be read shows `unknown`.

MySQL support status uses calendar months before the support end date:

| Status | When |
|---|---|
| `ok` | More than 12 months before support ends |
| `yellow` | 12 months or less before support ends |
| `red` | 6 months or less before support ends, or after it has ended |
| `unknown` | The MySQL version can't be read or isn't listed |

The footer badge shows for `yellow`, `red` and `unknown`.

**Adding a support date:** add a `"<major>.<minor>": SupportEnd(date(YYYY, M, D), "<source>")` entry to `MYSQL_SUPPORT_END` in [robotframework_historic/system_info.py](robotframework_historic/system_info.py). Use Azure's published date when it exists. Otherwise, use the MySQL community date with the source `"MySQL community (Azure date not yet published)"`. Add a status test in `tests/test_system_info.py`, and bump the version in `version.py`.

**Replacing a provisional date:** when Azure publishes a date for a version that uses a community date (8.4 today), replace both the date and the source, update its tests, and bump the version.

---

## Running tests

The pytest suite runs in a `tests` compose service against the seeded MySQL. No venv or host Python is needed; you only need Git and Docker with the Compose plugin (`docker compose version` should print a version).

Run every command from the root of your working copy (the clone or worktree you are developing in), the folder that contains `docker-compose.yml`. Running them anywhere else fails with `no configuration file provided: not found`.

Local MySQL runs 8.4. If you have a `db_data` volume from an older MySQL setup (5.7 or 8.0), run `docker compose down -v` once first. The `db` container won't start on a 5.7 volume, and logins fail on an 8.0 volume because its accounts use `mysql_native_password`, which 8.4 disables by default.

1. Start the database. On first start MySQL loads the seed data; the tests wait up to 120 s for it:
   ```
   docker compose up -d db
   ```
2. Run the full suite. The first run builds the `tests` image. Expect a summary like `96 passed`:
   ```
   docker compose --profile test run --rm tests
   ```
3. Optional: run a single file, or pass any other pytest arguments:
   ```
   docker compose --profile test run --rm tests pytest tests/test_delete_flow.py -v
   ```
4. When finished, stop the stack and delete the database volume:
   ```
   docker compose --profile test down -v
   ```

The repo is mounted into the container, so local code edits are picked up without rebuilding. Rebuild with `docker compose --profile test build tests` only after changing `requirements.txt` or `requirements-test.txt`.

Tests leave the seed DBs unchanged; destructive tests use throwaway `pytest_<hex>` databases. The same suite runs in the `build-and-smoke` PR check.

### Lint

Python code is formatted and linted with [ruff](https://docs.astral.sh/ruff/) `0.17.8` (config in `pyproject.toml`). The `lint` PR check runs:

```bash
ruff format --check .
ruff check .
```

---

## How to use in project

 - __Step 1:__ Create project in robotframework-historic - [guide](https://bit.ly/38JskhS)

 - __Step 2:__ Push execution results to project - [guide](https://bit.ly/2U62HUf)

 - __Step 3:__ Open robotframework-historic to view historical results

---

Thanks for using robotframework-historic

 - What’s your opinion on this report?
 - What’s the feature I should add?

If you have any questions / suggestions / comments on the report, please feel free to reach me at

 - Email: <a href="mailto:adiralashiva8@gmail.com?Subject=Robotframework%20historic" target="_blank">`adiralashiva8@gmail.com`</a>
 - Slack: <a href="https://robotframework.slack.com/messages/robotframeworkhistoric" target="_blank">`robotframeworkhistoric`</a>
 - LinkedIn: <a href="https://www.linkedin.com/in/shivaprasadadirala/" target="_blank">`shivaprasadadirala`</a>
 - Twitter: <a href="https://twitter.com/ShivaAdirala" target="_blank">`@ShivaAdirala`</a>

---

:star: repo if you like it

---
