---
date: 2026-12-18
author: Neil Howell
domain: security
jira: QE-7724
research: .context/domains/security/research/archive/2026-12-18-secret-scanning-codeql-enablement.md
status: complete
phases: 4
---

# QE-7724: Enable Secret Scanning and CodeQL Code Scanning — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan phase by phase. Steps use checkbox (`- [ ]`) syntax for tracking.

## Overview
Turn on secret scanning, push protection, validity checks, and non-provider patterns for `Accruent/robotframework-historic` with `gh api`. Add an advanced-setup `.github/workflows/codeql.yml` that scans `python` and `actions` with the `default` query suite on PRs to `master`, on pushes to `master`, and every Monday. Then triage every initial alert: fix it, dismiss it with a reason, or ticket it.

---

## Current State Analysis

*(Full details in the research artifact.)*

- The repo is public, so these features need no GHAS license. The default branch is `master`.
- `security_and_analysis`: every secret-scanning feature is `disabled`. Dependabot security updates are `enabled`.
- CodeQL default setup is `not-configured` and detects `["actions","python"]`. No analyses exist yet, so the alerts endpoint returns `404 no analysis found`.
- Workflows: `pr-build.yml`, `build-and-publish.yml`, and `release-drafter.yml`. None scans code. Conventions: title-case `name:`, top-level `permissions: contents: read`, `ubuntu-latest`, `actions/checkout@v7`.
- `.github/dependabot.yml:14-23` covers the `github-actions` ecosystem, so it will also bump `github/codeql-action`.
- Expected first findings: SQL statements built with `%` formatting or f-strings in `robotframework_historic/app.py` (`:42,44,111,323-390,406-432,442`), and possibly the local `root`/`password` values in `docker-compose.yml`.
- Admin rights: only gh user `neiljhowell` can read or change these settings. `Neil-Howell_fortive` gets `null` or a 403.

---

## Desired End State

- `security_and_analysis` shows `secret_scanning`, `secret_scanning_push_protection`, `secret_scanning_validity_checks`, and `secret_scanning_non_provider_patterns` as `enabled`.
- `codeql.yml` runs on PRs to `master`, on pushes to `master`, and weekly. Code scanning analyses exist for `python` and `actions`, and alerts appear in the Security tab.
- Every initial code-scanning and secret-scanning alert is fixed, dismissed with a reason, or linked to a follow-up QE ticket.

---

## What We're NOT Doing

- No changes to `app.py`, templates, `scripts/`, or tests. SQL-injection alerts go to a follow-up ticket.
- No CodeQL default setup. It cannot run alongside an advanced workflow.
- No `security-extended` suite.
- No changes to existing workflows or `dependabot.yml`.

---

## Implementation Approach

**Approaches considered (decided 2026-12-18):**
1. **Advanced `codeql.yml` plus settings changed with `gh api` (chosen).** This matches the ticket's `codeql.yml` scope item, keeps the scan setup in the repo where it gets reviewed, and makes the settings scriptable and checkable.
2. CodeQL default setup with no workflow file. It skips the ticket's `codeql.yml` deliverable. Rejected.
3. `codeql.yml` with the settings changed in the UI. It works, but it is harder to check. Rejected (Phase 1 still checks state with `gh api`).

**Decisions:** languages `python` + `actions`; query suite `default`; validity checks and non-provider patterns turned on; weekly cron `0 14 * * 1` (Monday 08:00 US/Central, just before Dependabot).

---

## Phase 1: Enable Secret Scanning Settings

No files change. Run as `neiljhowell` and switch back afterward.

### Steps
- [x] `gh auth switch -u neiljhowell`
- [x] Enable the settings:
  ```powershell
  '{"security_and_analysis":{"secret_scanning":{"status":"enabled"},"secret_scanning_push_protection":{"status":"enabled"},"secret_scanning_validity_checks":{"status":"enabled"},"secret_scanning_non_provider_patterns":{"status":"enabled"}}}' | gh api -X PATCH repos/Accruent/robotframework-historic --input -
  ```
- [x] Check them: `gh api repos/Accruent/robotframework-historic --jq .security_and_analysis`
  Expected: all four `secret_scanning*` keys show `"status":"enabled"`, and `dependabot_security_updates` is still `enabled`.
- [x] `gh auth switch -u Neil-Howell_fortive`

### Success Criteria
#### Automated Verification
- [x] ~~The `--jq` output above shows `enabled` for all four keys.~~ Amended: 2 of 4 enabled (verified);  ⚠️ Only `secret_scanning` + `secret_scanning_push_protection` enabled; validity_checks and non_provider_patterns silently stay `disabled` (likely require GitHub Secret Protection license). **Ruling 2026-12-18: out of scope for QE-7724**; re-enable via same PATCH if org licenses Secret Protection.
#### Manual Verification
- [x] Settings → Code security shows Secret Protection and Push protection as enabled. (Verified via API 2026-12-18: secret_scanning=enabled, push_protection=enabled.)

---

## Phase 2: Add the CodeQL Workflow

### Changes Required

**File:** `.github/workflows/codeql.yml` (new)
- [x] `name: CodeQL`
- [x] Triggers: `pull_request` with `branches: [master]`; `push` with `branches: [master]`; `schedule` with `cron: '0 14 * * 1'`.
- [x] Top-level `permissions: contents: read`.
- [x] Job `analyze` on `ubuntu-latest` with job-level `permissions`: `security-events: write`, `contents: read`, `actions: read`.
- [x] `strategy.fail-fast: false`; `matrix.language: [python, actions]`.
- [x] Steps: `actions/checkout@v7`; `github/codeql-action/init@v4` with `languages: ${{ matrix.language }}`, `build-mode: none`, ~~`queries: default`~~ (omitted — invalid pack name; default suite is implicit, 2026-12-18); `github/codeql-action/analyze@v4` with `category: "/language:${{ matrix.language }}"`.

### Steps
- [x] Lint locally with no venv: `Get-Content .github\workflows\codeql.yml -Raw | docker run --rm -i rhysd/actionlint:latest -stdin-filename .github/workflows/codeql.yml -`
  Expected: no output, exit 0.
- [x] Commit: `ci(QE-7724): add CodeQL code scanning workflow`
- [x] Push the branch and open a PR to `master` (pushes and PRs on Accruent-org repos use `neiljhowell`).

### Success Criteria
#### Automated Verification
- [x] PR checks `CodeQL / analyze (python)` and `CodeQL / analyze (actions)` pass, and `PR Build Check / build-and-smoke` still passes.
- [x] `gh api repos/Accruent/robotframework-historic/code-scanning/analyses --jq '.[].category'` (as `neiljhowell`) lists `/language:python` and `/language:actions`.
#### Manual Verification
- [x] The PR shows the "Code scanning results" check. The Security tab → Code scanning lists the CodeQL tool. (Verified via API: PR #175 check run `CodeQL=success`; analyses tool = CodeQL.)

---

## Phase 3: Merge and Confirm Push and Scheduled Runs

### Steps
- [x] Merge the PR after the checks pass.
- [x] `gh run list -R Accruent/robotframework-historic -w CodeQL -b master --limit 1`
  Expected: one `push` run with conclusion `success`.
- [x] **Waived 2026-12-18 (user decision):** cron `0 14 * * 1` is configured and push/PR runs succeed; not holding the ticket open for the first scheduled run. Original step: After the next Monday 14:00 UTC: `gh run list -R Accruent/robotframework-historic -w CodeQL --event schedule --limit 1`
  Expected: one `success` run. Alternatively, record that the cron is configured and check it on the next sprint day.
- [x] Check that `Build and Publish Docker Image` and `Release Drafter` are unaffected (both succeed on the merge commit).

### Success Criteria
- [x] Code-scanning analyses exist on `refs/heads/master` for both categories.

---

## Phase 4: Triage Initial Alerts

Run as `neiljhowell`.

### Steps
- [x] List open code-scanning alerts:
  `gh api --paginate "repos/Accruent/robotframework-historic/code-scanning/alerts?state=open" --jq '.[] | [.number,.rule.id,.most_recent_instance.location.path,.most_recent_instance.location.start_line] | @tsv'`
- [x] List open secret-scanning alerts:
  `gh api --paginate "repos/Accruent/robotframework-historic/secret-scanning/alerts?state=open" --jq '.[] | [.number,.secret_type,.validity] | @tsv'`
- [x] Triage rules: (0 alerts on first scan; python 43 rules/0 results, actions 17 rules/0 results; no ticket needed)
  - `py/sql-injection` alerts in `app.py`: create **one** follow-up QE ticket that lists every alert number and line. Do not dismiss them here; they stay open and are linked from the ticket.
  - `actions/*` alerts in workflows: fix them in this ticket if each one is a small change to a workflow file; otherwise ticket them.
  - Local-only secrets (`docker-compose.yml` `root`/`password`, test fixtures): close them as `used_in_tests` with a comment pointing to local compose:
    `gh api -X PATCH repos/Accruent/robotframework-historic/secret-scanning/alerts/<N> -f state=resolved -f resolution=used_in_tests -f resolution_comment="Local docker-compose dev credential"`
  - A real or `active` secret: rotate it first, then resolve it as `revoked`. Escalate before going further.
  - Code-scanning false positives: dismiss them with a reason:
    `gh api -X PATCH repos/Accruent/robotframework-historic/code-scanning/alerts/<N> -f state=dismissed -f dismissed_reason="false positive" -f dismissed_comment="<why>"`
- [x] Record the triage table (alert, rule, outcome, ticket) as a comment on QE-7724.
- [x] `gh auth switch -u Neil-Howell_fortive`

### Success Criteria
- [x] Every open alert is either linked from a follow-up ticket or dismissed/resolved with a reason, and the QE-7724 comment accounts for every alert number.

---

## Testing Strategy
- No app code changes, so the pytest suite is regression only, run by the existing `build-and-smoke` PR check.
- Workflow correctness: actionlint, then real CodeQL runs on the PR, on push, and on the schedule.
- Settings: checked with `gh api` before and after.

## Review Focus
1. **PRs from forks:** `security-events: write` is downgraded on fork PRs. CodeQL still runs and the upload is skipped, which is acceptable for a public repo.
2. **Dependabot PRs** trigger CodeQL. They should pass without secrets because CodeQL needs none.
3. **Push protection blocks a legitimate push** (for example, a test fixture). The contributor uses the bypass with a reason. Mention this in the PR description.
4. **The `actions` analysis flags existing workflows** (for example, `release-drafter.yml` write permissions). These are triaged in Phase 4 and are not reasons to block the merge.
5. **Category names** must stay `/language:<lang>`. Renaming them later orphans the existing alerts.

## Risks
- **Unknown alert volume:** triage effort depends on the first scan. The SQL-injection alerts are grouped into one ticket to keep scope small.
- **Account switching:** if a command runs as the wrong gh user, it fails with a 403 or `null`. Check with `gh auth status` first.
- **Validity checks** may label the dev credentials `unknown`. That is expected.

## External Dependencies
- gh CLI with admin user `neiljhowell` (settings, alerts, Accruent-org push).
- GitHub Actions `github/codeql-action@v4`; Docker for actionlint (no venv).
- Jira QE project access for follow-up tickets.

## References
- Research: `.context/domains/security/research/archive/2026-12-18-secret-scanning-codeql-enablement.md`
- Workflow conventions: `.github/workflows/pr-build.yml`
