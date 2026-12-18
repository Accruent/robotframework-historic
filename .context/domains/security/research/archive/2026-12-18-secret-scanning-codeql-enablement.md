---
date: 2026-12-18
author: Neil Howell
domain: security
jira: QE-7724
scope: ".github/workflows/*.yml, .github/dependabot.yml, robotframework_historic/app.py, robotframework_historic/templates/*.html, scripts/*.py, GitHub repo settings (security_and_analysis, code-scanning)"
status: complete
---

# Research: RF Historic Secret Scanning and CodeQL Enablement
## Jira: QE-7724 — robotframework-historic: Enable secret scanning and CodeQL code scanning

### Research Question
What do we need to know to fix QE-7724? Specifically: the current GitHub security settings on the repo, the existing workflow conventions a new `codeql.yml` would sit beside, the languages CodeQL would analyze, and the code areas the first scan is likely to report on.

### Summary
The repo `Accruent/robotframework-historic` is public, with default branch `master`. Secret scanning, non-provider patterns, push protection, and validity checks are all `disabled`. Dependabot security updates are `enabled`. CodeQL default setup is `not-configured` and would detect `actions` and `python`. There are no code scanning analyses yet (`404 no analysis found`). Reading these settings needs repo admin. The `Neil-Howell_fortive` account gets `null` / 403, and `neiljhowell` can read them. Four files sit in `.github/`: two build workflows (`pr-build.yml`, `build-and-publish.yml`), `release-drafter.yml`, and `dependabot.yml`. None of them scans code. `app.py` builds many SQL statements with Python `%` string formatting instead of driver parameters, and sets `app.secret_key` from a variable at startup.

---

### Detailed Findings

#### 1. Ticket Context (from Jira)
- Status: Develop.
- Scope: turn on secret scanning and push protection in repo settings (neiljhowell has admin). Add `.github/workflows/codeql.yml` for Python, running on PRs, on push to `master`, and on a weekly schedule. Triage the first scan results into follow-up tickets.
- Acceptance criteria: secret scanning and push protection show as enabled. CodeQL runs on PRs and weekly, and alerts appear in the Security tab. Every initial alert is fixed, dismissed with a reason, or ticketed.

#### 2. Current Repository Security Settings (GitHub API, 2026-12-18)
- `GET repos/Accruent/robotframework-historic` → `visibility: public`, `default_branch: master`.
- `security_and_analysis`:
  - `dependabot_security_updates`: enabled
  - `secret_scanning`: disabled
  - `secret_scanning_non_provider_patterns`: disabled
  - `secret_scanning_push_protection`: disabled
  - `secret_scanning_validity_checks`: disabled
- `GET .../code-scanning/default-setup` → `state: not-configured`, `languages: ["actions","python"]`.
- `GET .../code-scanning/alerts` → `404 no analysis found`.
- Repo languages by bytes: HTML 139,150; Python 57,794; Dockerfile 698.
- Access: as `Neil-Howell_fortive`, `security_and_analysis` returns `null` and default-setup returns 403 (needs `admin:repo_hook` scope). As `neiljhowell`, both return data.

#### 3. Existing Workflows — `.github/workflows/`
- `pr-build.yml`: runs on `pull_request` (`opened, synchronize, reopened`) to `master` (`:3-6`). Top-level `permissions: contents: read` (`:8-9`). Single job `build-and-smoke` on `ubuntu-latest` uses `actions/checkout@v7` (`:15`). It builds and starts the compose stack, runs curl smoke checks (`:23-37`), runs pytest via `docker compose --profile test run --rm tests` (`:40`), dumps logs on failure, and tears down with `down -v`.
- `build-and-publish.yml`: runs on push to `master`, closed PRs to `master`, and `workflow_dispatch` (`:3-11`). `permissions: contents: read` (`:13-14`). It builds and pushes the Docker image to ProGet using the `PROGET_USERNAME` and `PROGET_PASSWORD` secrets (`:40-45`).
- `release-drafter.yml`: runs on push to `master`. It has job-level `contents: write` and `pull-requests: write` and pins `release-drafter/release-drafter@v7.11.0` (`:9-19`).
- Conventions: action refs are major-version tags (`@v7`, `@v4`) except release-drafter, which uses a full version. The build workflows declare top-level read-only `permissions`. Every job runs on `ubuntu-latest`. Workflow `name:` values are title case.

#### 4. Dependabot — `.github/dependabot.yml`
- Two ecosystems: `pip` (`/`, `:3-13`) and `github-actions` (`/`, `:14-23`). Both run weekly on Monday at 09:00 US/Central and are grouped (`pip-all`, `actions-all`).
- Because the `github-actions` ecosystem covers `.github/workflows/`, Dependabot would also bump any action a new workflow adds.

#### 5. Python Code CodeQL Would Analyze — `robotframework_historic/app.py`
- There are 48 `execute(` calls. Some use driver parameters, for example `:56` (`TB_USERS WHERE email=%s`, `(email,)`), `:93`, and `:268-276`.
- Statements built with Python `%` formatting or f-strings:
  - `:42` `DROP DATABASE %s` and `:111` `Create DATABASE %s` (database name)
  - `:44`, `:347` `... Project_Name='%s'` (database or project name)
  - `:323`, `:361`, `:376` `Update TB_TEST SET Test_Comment='%s' WHERE Test_Id=%s` (`textField`, `rowField` form values)
  - `:332`, `:341`, `:344`, `:350`, `:365`, `:380` `... WHERE Execution_Id=%s` (`eid`, `data`)
  - `:390` `Test_Name LIKE '%{name}%' ...` (search term)
  - `:406`, `:429`, `:432` `TB_TEST` queries by `Execution_Id`
  - `:442` `USE %s` inside `use_db()`
- `:483` `app.secret_key = salt` (set in `main()`).
- Search of `templates/*.html` for `|safe` or `autoescape` found no matches.
- Other Python: `scripts/` (`migrate_qe7360.py`, `migrate_qe7617.py`, `rollback_qe7360.py`, `rollback_qe7617.py`), `tests/` (`conftest.py`, `test_*.py`), `setup.py`, `version.py`.

#### 6. Secrets Referenced in Repo Files
- `build-and-publish.yml` reads `secrets.PROGET_USERNAME`, `secrets.PROGET_PASSWORD`, and `secrets.GITHUB_TOKEN` (release-drafter). These are Actions secrets, not values stored in files.
- `docker-compose.yml` uses local-only `root` / `password` credentials (see the QE-7716 research, section 2). Secret scanning would see these literal values in history.

---

### Code References
- `.github/workflows/pr-build.yml:3-9` - PR trigger on `master`; read-only permissions
- `.github/workflows/build-and-publish.yml:3-14` - push / merged-PR / dispatch triggers; read-only permissions
- `.github/workflows/build-and-publish.yml:40-45` - ProGet secrets usage
- `.github/workflows/release-drafter.yml:9-19` - job-level write permissions, pinned action
- `.github/dependabot.yml:14-23` - github-actions ecosystem updates
- `robotframework_historic/app.py:42,44,111` - DB create/drop/delete built with `%` formatting
- `robotframework_historic/app.py:56,93,268-276` - parameterized `execute` calls
- `robotframework_historic/app.py:323-390` - comment update and test queries built with `%` / `{name}` formatting
- `robotframework_historic/app.py:442` - `USE %s` in `use_db()`
- `robotframework_historic/app.py:483` - `app.secret_key` assignment
- `.github/copilot-instructions.md:106` - `.context/domains/{domain}/` holds dev/planning artifacts

### Architecture Patterns
- CI lives entirely in GitHub Actions under `.github/workflows/`, one concern per file, all on `ubuntu-latest`.
- Least-privilege `permissions` are declared per workflow (top level) or per job when writes are needed.
- Dependabot owns version bumps for both pip and Actions, in grouped weekly PRs.
- Research and planning docs live in `.context/domains/{domain}/research/`, with completed docs moved to `archive/`.

### Constraints Discovered
- Changing secret scanning, push protection, or CodeQL default setup, and reading their state, needs repo admin, which only the `neiljhowell` account has. The `Neil-Howell_fortive` token lacks access.
- The repo is public, so secret scanning and CodeQL are available without GitHub Advanced Security licensing.
- CodeQL default setup and an advanced `codeql.yml` workflow are mutually exclusive. With default setup `not-configured`, an advanced workflow can be added without first turning anything off.
- A workflow that uploads CodeQL results needs `security-events: write`. The existing workflows grant only `contents: read` (or job-level write for release-drafter).
- Python CodeQL analysis needs no build step (`build-mode: none`). Default-setup detection also lists `actions` as an analyzable language.

### Potential Approaches
- **Settings:** enable via the repo Settings → Code security UI, or via `gh api -X PATCH repos/Accruent/robotframework-historic` with a `security_and_analysis` body (as `neiljhowell`).
- **CodeQL:** add `.github/workflows/codeql.yml` (advanced setup) with `pull_request`/`push` on `master` plus a `schedule` cron, matching existing permission and checkout conventions. Language matrix: `python` only (per the ticket) or `python` + `actions`.
- **Alternative:** turn on CodeQL default setup in settings with no workflow file. This does not match the ticket's explicit `codeql.yml` scope item.
- **Triage:** review alerts in the Security tab or with `gh api .../code-scanning/alerts` and `.../secret-scanning/alerts`. Then fix, dismiss with a reason, or create follow-up QE tickets.

### Open Questions
- Should the CodeQL matrix include `actions` as well as `python`?
- Which query suite should it use: `default` or `security-extended`?
- Weekly cron day and time: align with Dependabot (Monday 09:00 US/Central)?
- Should validity checks and non-provider patterns also be enabled, or only scanning and push protection?
- How many initial alerts will there be? This is unknown until the first analysis runs, and it decides the triage effort and follow-up ticket count.
