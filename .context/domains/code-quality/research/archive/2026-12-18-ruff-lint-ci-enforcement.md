---
date: 2026-12-18
author: Neil Howell
domain: code-quality
jira: QE-7725
scope: ".flake8, .github/workflows/pr-build.yml, requirements.txt, requirements-test.txt, setup.py, robotframework_historic/*.py, scripts/*.py, tests/*.py"
status: complete
---

# Research: RF Historic Repo-Wide Lint Cleanup and CI Enforcement with Ruff
## Jira: QE-7725 — robotframework-historic: Repo-wide lint cleanup and CI enforcement with ruff

### Research Question
What do we need to know to fix QE-7725? Specifically: the current lint configuration, how many files and violations ruff reports with the ticket's rule sets, where the manual-fix items live, and how `pr-build.yml` is structured today.

### Summary
The repo has a `.flake8` file (line length 88, `E203` ignored) but no `pyproject.toml`, `ruff.toml`, pre-commit config, or CI lint step. `pr-build.yml` runs only a Docker build, a curl smoke test, and pytest inside Docker. There are 14 tracked `.py` files. Locally, with ruff 0.9.10: `ruff format --check` would reformat 8 files, and `ruff check --select E,F,W,B,SIM,S,UP` reports 213 violations. Most are `S101` (72, all in tests), `E501` (50), `UP031` (49), and `S608` (27). flake8 reports 125, matching the ticket. The ticket's manual items are real: `import config` is unused at `app.py:10`, the bare `except:` is at `app.py:291`, and `config~=0.5.1` is line 1 of `requirements.txt`.

---

### Detailed Findings

#### 1. Ticket Context (from Jira)
- Status: Develop. Found during QE-7657 review.
- Scope: replace flake8/black with ruff (format + lint), enabling `B`, `SIM`, `S`, `UP`. Commit 1 is formatting only. Commit 2 is manual fixes: bare `except` → `except Exception:`, remove `import config` and `config~=0.5.1`, review hand-wrapped SQL strings. Add `ruff check` and `ruff format --check` to `pr-build.yml`.
- Acceptance criteria: `ruff check` and `ruff format --check` pass. `pr-build.yml` fails on lint violations. `tests/test_smoke.py` passes. Docker rebuild and dashboard smoke check are OK.

#### 2. Existing Lint Configuration
- `.flake8`: `max-line-length = 88` ("Match black's default line length"), `extend-ignore = E203`.
- No `pyproject.toml`, `ruff.toml`, `setup.cfg`, `tox.ini`, or `.pre-commit-config.yaml` exists.
- `README.md`, `.github/`, `Dockerfile`, and `tests/Dockerfile` don't mention flake8, black, or ruff.
- No lint tool appears in `requirements.txt` or `requirements-test.txt` (which only has `pytest~=9.2`).
- `setup.py:8-9` reads `requirements.txt` line by line into `install_requires` (`setup.py:32`), so removing `config` there also removes it from the published package's dependencies.

#### 3. CI Workflow (`.github/workflows/pr-build.yml`)
- Triggers on `pull_request` to `master` (opened/synchronize/reopened). `permissions: contents: read`.
- One job, `build-and-smoke`, on `ubuntu-latest`: `actions/checkout@v7` → `docker compose build rfhistoric` → `docker compose up -d` → curl smoke checks (`/`, dashboard, metrics, tmetrics, compare, `edelete` 403) → `docker compose --profile test run --rm tests` → dump logs on failure → `docker compose down -v`.
- No `actions/setup-python` step. Python only exists inside containers (`python:3.14` base image). The tests container is built from `tests/Dockerfile`.
- Other workflows: `build-and-publish.yml`, `codeql.yml`, `release-drafter.yml`.

#### 4. Formatting State (`ruff format --check`, ruff 0.9.10)
- Would reformat (8): `robotframework_historic/app.py`, `robotframework_historic/args.py`, `scripts/migrate_qe7360.py`, `scripts/rollback_qe7360.py`, `setup.py`, `tests/conftest.py`, `tests/test_access_control.py`, `tests/test_delete_flow.py`.
- Already formatted (6): `__init__.py`, `version.py`, `scripts/migrate_qe7617.py`, `scripts/rollback_qe7617.py`, `tests/test_schema.py`, `tests/test_smoke.py`.
- The ticket says black would reformat 5 files. Ruff's formatter flags 8.

#### 5. Lint State (`ruff check --select E,F,W,B,SIM,S,UP`)
| Rule | Count | Where |
|---|---|---|
| S101 assert | 72 | tests only (conftest 3, test_access_control 20, test_delete_flow 29, test_schema 15, test_smoke 5) |
| E501 line-too-long | 50 | app.py 37, migrate_qe7360 6, rollback_qe7360 4, setup.py 2, args.py 1 |
| UP031 printf-format | 49 | app.py 18, migrate_qe7617 12, rollback_qe7617 9, migrate_qe7360 5, rollback_qe7360 5 |
| S608 hardcoded SQL | 27 | app.py 16, test_delete_flow 7, conftest 3, test_smoke 1 |
| UP032 / UP030 / UP015 / UP034 | 3 / 2 / 1 / 1 | auto-fixable |
| F401 unused import | 1 | `app.py:10` `import config` |
| E722 bare except | 1 | `app.py:291` |
| B012 return in finally | 1 | `app.py:157` |
| S311 random | 1 | `app.py:482` |
| S104 bind all interfaces | 1 | `args.py:39` |
| S105 hardcoded password | 1 | `tests/conftest.py:73` (`secret_key`) |
| S603 subprocess | 1 | `tests/test_schema.py:28` |

- No `SIM` violations were reported.
- 8 are auto-fixable with `--fix`. 43 more are available with `--unsafe-fixes`.

#### 6. SQL Strings
- The `S608` and `UP031` hits in `app.py` and the `scripts/` files are mostly `%`-formatted SQL. The existing `.github/instructions/sql-parameterization.instructions.md` rule already governs these (allow-listed identifiers vs. untrusted values).
- Changing `%`-formatted SQL to f-strings (`UP031`) leaves the queries built the same way. `S608` stays flagged either way.

---

### Code References
- `.flake8:1-4` - current flake8 config (88 cols, ignore E203)
- `.github/workflows/pr-build.yml` - PR CI job; no lint step
- `requirements.txt:1` - `config~=0.5.1`
- `setup.py:8-9,32` - requirements.txt feeds `install_requires`
- `robotframework_historic/app.py:10` - unused `import config`
- `robotframework_historic/app.py:157` - `return` inside `finally` (B012). It is in the `/newdb` POST handler: `except Exception as e: print(...)`, then `finally: return redirect(url_for('index'))`.
- `robotframework_historic/app.py:291` - bare `except:`
- `robotframework_historic/app.py:482` - `random` usage (S311)
- `robotframework_historic/args.py:39` - default host `0.0.0.0` (S104)
- `tests/conftest.py:73` - test `secret_key` (S105)
- `tests/test_schema.py:28` - `subprocess` call (S603)

### Architecture Patterns
- The code uses black style at 88 columns, set by `.flake8`.
- CI runs everything through Docker Compose. Runners have no host Python toolchain.
- Schema scripts in `scripts/` are run by hand and are linted along with the app.
- Review rules in `.github/instructions/` (SQL, route guards, Jinja) are part of the pre-PR process documented in `.github/copilot-instructions.md`.

### Constraints Discovered
- `S101` will fail on every pytest `assert` unless it is ignored for `tests/**`.
- Most `S608` hits are intentional `%`-formatted SQL with allow-listed identifiers. A clean `ruff check` needs a fix, a `# noqa`, or a per-file ignore for each one.
- `E501` remains for long SQL and strings after `ruff format`, because the formatter does not split string literals.
- The container and the local machine both use Python 3.14, but the `UP` fixes depend on `target-version`, and no `requires-python` is declared in `setup.py`.
- Ruff is not pinned anywhere yet. The local version (0.9.10) may give different results from the version CI installs.
- A lint step in `pr-build.yml` needs either `actions/setup-python` plus ruff, or a ruff action. Nothing in the current job provides this.

### Potential Approaches
- Config location: a new `pyproject.toml` `[tool.ruff]` section or a standalone `ruff.toml`. Either way, delete `.flake8`.
- Test asserts: a `per-file-ignores` entry for `tests/**` (`S101`, and possibly `S608`/`S105`/`S603`), or inline `# noqa`.
- `S608` in app/scripts: per-line `# noqa: S608` with a reason, a per-file ignore, or converting to parameterized queries where values are involved.
- `E501`: set `line-length = 88` and wrap lines by hand, or ignore `E501` and let the formatter control length.
- CI: a separate `lint` job (fast, no Docker) or a step added before `Build image` in `build-and-smoke`.

### Open Questions
- Should `S608`/`UP031` fixes go beyond "review hand-wrapped SQL strings", for example by converting value interpolation to parameters?
- Is `B012` (`app.py:157`) and `S311` (`app.py:482`) behaviour intended? Should they be fixed or suppressed?
- Which ruff version should be pinned, and where (`requirements-test.txt` or the workflow)?
- Should a separate lint job be a required status check? No rulesets exist on `master` (per the QE-7726 research).
