---
date: 2026-12-21
author: Neil Howell
domain: code-quality
jira: QE-7725
research: .context/domains/code-quality/research/archive/2026-12-18-ruff-lint-ci-enforcement.md
status: complete
completed: 2026-12-22
phases: 4
---

# QE-7725: Repo-Wide Lint Cleanup and CI Enforcement with Ruff — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan phase by phase. Steps use checkbox (`- [ ]`) syntax for tracking.

## Overview
Replace `.flake8` and the black-style convention with ruff, configured in a new `pyproject.toml`. Make two commits on the code: one for formatting only, and one for manual fixes. Then add a separate `lint` job to `pr-build.yml` so that a lint violation fails the PR check. Leave the way SQL queries are built unchanged.

---

## Current State Analysis

*(Full details in the research artifact.)*

- `.flake8` sets 88 columns and `extend-ignore = E203`. No `pyproject.toml` or `ruff.toml` exists, and no lint tool is pinned.
- `.github/workflows/pr-build.yml` has one job, `build-and-smoke`, which runs everything in Docker. It has no host Python and no lint step.
- Ruff 0.9.10 would reformat 8 of the 14 `.py` files. `ruff check --select E,F,W,B,SIM,S,UP` reports 213 violations: S101 72 (tests only), E501 50, UP031 49, S608 27, and singles for F401, E722, B012, S311, S104, S105 and S603.
- Manual items:
  - `app.py:10` `import config` is unused.
  - `app.py:291` has a bare `except:`.
  - `app.py:157` has `return redirect(...)` inside `finally` (B012) in the `/newdb` POST handler.
  - `app.py:481-482` builds `app.secret_key` with `random.choice` (S311).
  - `args.py:39` defaults the host to `0.0.0.0` (S104).
  - `requirements.txt:1` is `config~=0.5.1`. It flows into `install_requires` through `setup.py:8-9,32`.

## Desired End State

- `ruff format --check .` and `ruff check .` pass with ruff `0.17.8`.
- A new `lint` job in `pr-build.yml` runs both commands and fails the PR when either one fails.
- `config` no longer appears in the code or the requirements.
- The pytest suite and the curl smoke checks in `build-and-smoke` still pass.
- The dashboard works after a Docker rebuild.

## What We're NOT Doing

- No SQL parameterization or query rewrites. S608 gets a per-line `# noqa: S608` with a reason, and SQL strings keep `%` formatting (UP031 suppressed on those lines). This was decided on 2026-12-21.
- No pre-commit hook. No branch-protection or required-check change (no rulesets exist on `master`).
- No behavior change beyond the lint fixes. (Revised 2026-12-21: this now ships as its own patch release, `0.3.3`, in Phase 4, so a problem can be traced and rolled back without involving the MySQL release.)

---

## Implementation Approach

**Approaches considered (SQL handling, decided 2026-12-21):**
1. **Reformat only, with per-line `# noqa: S608` and a reason; leave UP031 on SQL lines (chosen).** Query behavior does not change, and each suppression can still be reviewed.
2. Convert value interpolation to DB-API parameters and `noqa` only the identifier interpolation. This is a larger, riskier change beyond the ticket. Rejected.
3. A per-file ignore for S608 and UP031 on `app.py` and `scripts/`. Least churn, but it hides new SQL issues. Rejected.

**Other decisions (2026-12-21):**
- B012: fix it by moving the redirect out of `finally`.
- CI: a separate `lint` job using `actions/setup-python` and `pip install ruff==0.17.8`. Ruff is pinned in the workflow only.
- Config: `pyproject.toml` `[tool.ruff]`. E501 is ignored, so the formatter owns line length.

**My calls (correct me if wrong):**
- S311: switch to `secrets.choice`. The key is still random per process, and this removes a weak-RNG secret instead of suppressing it.
- S104: `# noqa: S104`, because binding to `0.0.0.0` is intentional for the container.
- SQL lines flagged UP031: `# noqa: S608, UP031` on the same line. Non-SQL UP031 and UP032 hits are auto-fixed.
- `tests/**` per-file ignores cover `S101`, `S105`, `S603` and `S608`. These are test-only patterns.

---

## Phase 1: Ruff Config and Formatting-Only Commit

### Changes Required

**File:** `pyproject.toml` (new). Only a `[tool.ruff]` section; do not add `[project]` or `[build-system]`, so `setup.py` stays the build entry point.
- [x] `[tool.ruff]`: `line-length = 88`, `target-version = "py314"`.
- [x] `[tool.ruff.lint]`: `select = ["E", "F", "W", "B", "SIM", "S", "UP"]`, `ignore = ["E501"]`.
- [x] `[tool.ruff.lint.per-file-ignores]`: `"tests/**" = ["S101", "S105", "S603", "S608"]`.

**File:** `.flake8`
- [x] Delete it.

### Steps
- [x] Install the pinned tool on the host (no venv): `python -m pip install --user ruff==0.17.8`
- [x] `python -m ruff format .`
  Expected: about 8 files reformatted. The count may differ from the 0.9.10 numbers.
- [x] `python -m ruff format --check .`
  Expected: `14 files already formatted`.
- [x] `git diff --stat` touches only `.py` files plus `pyproject.toml` and `.flake8`. Inspect the diff to confirm it is whitespace and quote changes only.
- [x] Commit: `style(QE-7725): adopt ruff config and reformat all Python files`

### Success Criteria
- [x] `docker compose up -d db; docker compose --profile test run --rm tests` gives the same pass count as `master`, with exit 0. Tear down with `docker compose --profile test down -v`.

---

## Phase 2: Manual Lint Fixes

### Changes Required

**File:** `robotframework_historic/app.py`
- [x] `:10`: remove `import config`.
- [x] `/newdb` POST handler (`:154-157`): remove the `finally:` and put `return redirect(url_for('index'))` after the `try/except`, at the same indent as `try`. The caught `Exception` still prints and redirects.
- [x] `:291`: change `except:` to `except Exception:`.
- [x] `:481-482`: use `secrets.choice(letters)` and add `import secrets`. Remove `import random` if nothing else uses it.
- [x] Each S608 line: add `# noqa: S608` (and `UP031` where it is flagged), with a short reason such as `-- identifiers from allow-listed db names`. Don't change the query text.

**File:** `robotframework_historic/args.py`
- [x] `:39`: add `# noqa: S104` with a reason saying the container must listen on all interfaces.

**Files:** `scripts/migrate_qe7360.py`, `scripts/rollback_qe7360.py`, `scripts/migrate_qe7617.py`, `scripts/rollback_qe7617.py`
- [x] UP031 and S608 on SQL lines get the same `noqa` treatment. Any non-SQL `%`-format strings are auto-fixed.

**File:** `requirements.txt`
- [x] Delete line 1, `config~=0.5.1`.

### Steps
- [x] `python -m ruff check . --fix`. This applies only safe fixes (UP015/UP030/UP032/UP034 and similar). Review the diff, then reformat: `python -m ruff format .`
- [x] Make the manual edits above.
- [x] `python -m ruff check . --statistics`
  Expected: `All checks passed!`
- [x] `python -m ruff format --check .`
  Expected: all files formatted.
- [x] `git grep -n "config" -- requirements.txt robotframework_historic/app.py`
  Expected: no `import config` and no `config~=` line. App variables such as `app.config` are fine.
- [x] Commit: `fix(QE-7725): resolve ruff findings (bare except, B012, unused config dep, S311)`

### Success Criteria

#### Automated Verification
- [x] `docker compose build rfhistoric; docker compose up -d db; docker compose --profile test run --rm tests` passes with the same count as Phase 1. `tests/test_smoke.py` passes.

#### Manual Verification
- [x] `docker compose up -d`. Unauthenticated `(Invoke-WebRequest http://localhost:5001/).StatusCode` returns `200`. In a browser, `/rf_full_data/dashboard` renders.
- [x] Log in as Lead and POST `/newdb` with a new project name. It still redirects to `/`, and the project appears. This exercises the B012 change.
- [x] `docker compose logs rfhistoric` shows no `ModuleNotFoundError` and no `Traceback`.
- [x] Tear down with `docker compose --profile test down -v`, then confirm `docker compose ps -a` is empty.

---

## Phase 3: CI Lint Gate and Docs

### Changes Required

**File:** `.github/workflows/pr-build.yml`
- [x] Add a job `lint` on `ubuntu-latest`, alongside `build-and-smoke` and with no `needs`. Steps:
  - `actions/checkout@v7`
  - `actions/setup-python@v6` with `python-version: "3.14"`
  - `pip install ruff==0.17.8`
  - `ruff format --check .`
  - `ruff check --output-format=github .`
- [x] Keep `permissions: contents: read`.

**File:** `README.md`
- [x] In the development and testing section, add a short "Lint" note with `ruff format --check .` and `ruff check .` (ruff `0.17.8`).

**File:** `.github/copilot-instructions.md`
- [x] Under Codebase Conventions, add one line: lint and format with ruff (config in `pyproject.toml`), enforced by the `lint` job in `pr-build.yml`.

### Steps
- [x] Commit: `ci(QE-7725): enforce ruff format and lint in PR build`
- [x] Run the Pre-PR Copilot review (required, because `robotframework_historic/`, `scripts/` and `.github/workflows/` change). Address or dismiss each finding in the PR description.
- [x] Push and open the PR. The PR template's checkbox for the Copilot review must be ticked.
- [x] Negative check: push a throwaway commit to the PR branch that adds `import os` (unused) to `robotframework_historic/args.py`. Confirm `lint` fails with an F401 annotation. Then revert it with `git revert` and push.

### Success Criteria
- [x] On the PR, `lint` and `build-and-smoke` both pass on the final commit.
- [x] The negative check showed `lint` failing on a violation.

---

## Phase 4: Release 0.3.3

Released on its own, ahead of the MySQL upgrade, so a regression traces to this change set alone. Follow `docs/RELEASE.md`.

### Changes Required

**File:** `version.py`
- [x] `VERSION = "0.3.3"` (from `0.3.2`), committed to PR #180.

### Steps
- [x] Before merging, record the digest currently running (the rollback target), using `docs/RELEASE.md` step 3. Recorded after the merge but before the restart: `sha256:62358de4b7056339933e328b9eb210eee2596560a32c2c880bf6b62618fc04ea`.
- [x] Merge #180 to `master`. Confirm `Build and Publish Docker Image` pushes `:latest` and `:0.3.3`.
- [x] `kubectl ... rollout restart deploy/rfhistoric-depl`, then `rollout status`.
- [x] Run the post-release smoke check in `docs/RELEASE.md`.
- [x] Log in as Lead in the deployed app, then log out. This exercises the `secrets.choice` session key.
- [x] Publish the Release Drafter draft as `v0.3.3` and mark it Latest.

### Success Criteria
- [x] The smoke check passes, and the pod logs show no `ModuleNotFoundError` or `Traceback`.
- [x] If it fails, roll back to the recorded digest using `docs/RELEASE.md` → Rollback. *(N/A: the smoke check passed, so no rollback was needed.)*

---

## Testing Strategy
- No new pytest tests. This is formatting plus behavior-preserving fixes, and the existing suite is the regression net. The smoke tests cover `/`, dashboard, metrics, tmetrics, compare, and `edelete` 403.
- The B012 path (`/newdb` POST) has no automated coverage, so it is checked manually in Phase 2.

## Review Focus
1. **Formatting commit is behavior-neutral:** the Phase 1 diff must contain no token changes. `ruff format` guarantees this, so verify with the test run.
2. **`/newdb` on DB error:** it still redirects to `/` and does not raise a 500 after the `finally` is removed. Checked manually in Phase 2.
3. **Session secret:** `secrets.choice` still produces a 12-char key at import time, so login and logout keep working. Checked through the Lead login in Phase 2.
4. **`config` removal:** no runtime import remains, and the container starts. Phase 2 checks the logs.
5. **Ruff version drift:** CI and local must both use `0.17.8`. A mismatch can produce different findings.

## Risks
- **Rule counts differ from the research** (0.9.10 → 0.17.8). New rules or changed defaults may surface new hits. Fix them, or `noqa` them with a reason. Don't widen the ignores.
- **Large formatting diff** can conflict with open PRs. Merge soon after approval.
- **`noqa` volume on SQL** (~27) is noise, but it is intentional and traceable to the `sql-parameterization` rule. **Deferred:** the `S608` sites are existing string-built SQL that this ticket did not change. Parameterizing them is follow-up work (best done alongside the MySQL upgrade), so the suppressions are not an approval of that SQL.
- **`setup.py` packaging:** dropping `config` changes `install_requires` for the next PyPI or package build. This is intended.
- **Sequencing with the MySQL 5.7 → 8.0 → 8.4 upgrade:** merge and release (`0.3.3`) this before the MySQL work, so the migration diffs aren't mixed with formatting and each release rolls back on its own.
  - This work changes no SQL text, so it neither helps nor hurts the upgrade itself.
  - The `# noqa: S608` markers give the migration a greppable checklist of dynamic SQL.
  - The dashboard queries at `app.py:187-195`, which mix aggregate and plain columns with no `GROUP BY` and fail under `ONLY_FULL_GROUP_BY`, belong to the MySQL ticket, not this one (see `.context/domains/dependency-management/research/archive/2026-12-08-mysql-57-to-80-upgrade.md`).

## External Dependencies
- Host Python 3.14 with `pip install --user ruff==0.17.8` (no venv). Docker and docker compose for the test runs.
- GitHub Actions `actions/setup-python@v6` and PyPI access from the runners.

## References
- Research: `.context/domains/code-quality/research/archive/2026-12-18-ruff-lint-ci-enforcement.md`
- Rules: `.github/instructions/sql-parameterization.instructions.md`, `.github/instructions/lead-route-guards.instructions.md`
- Origin: QE-7657 review
