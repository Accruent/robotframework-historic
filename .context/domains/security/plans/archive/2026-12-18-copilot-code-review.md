---
date: 2026-12-18
author: Neil Howell
domain: security
jira: QE-7726
research: .context/domains/security/research/archive/2026-12-18-copilot-code-review.md
status: complete
phases: 4
---

# QE-7726: Documented Pre-PR Copilot Code Review — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan phase by phase. Steps use checkbox (`- [ ]`) syntax for tracking.

## Overview
Automatic Copilot code review is not available on `Accruent/robotframework-historic`, so this ticket follows its "If no" path. Record that decision on QE-7726. Document a required local Copilot review before each PR in `.github/copilot-instructions.md`. Add three path-scoped `.github/instructions/*.instructions.md` review-rule files (SQL, lead guards, Jinja autoescape). Add a minimal `.github/pull_request_template.md` with a review checkbox.

---

## Current State Analysis

*(Full details in the research artifact.)*

- `master` has no rulesets and no classic protection. PRs #172–#176 have no reviews.
- The Accruent org has Copilot Business with **0 seats**. Fortive/Accruent-Hub licenses can't be used in the `Accruent` org. QE-7681 closed CRAB for this repo as not viable.
- `.github/copilot-instructions.md` is the only Copilot guidance. There is no `.github/instructions/` directory and no PR template.
- Patterns the rules target: lead guards at `robotframework_historic/app.py:33,39,80,101,237,243` (`session.get('role') != 'lead'` → 403); parameterized SQL at `app.py:56`; `%`/f-string SQL as listed in the QE-7724 research §5; no `|safe`, `Markup`, `render_template_string`, or `autoescape` in `robotframework_historic/`.

---

## Desired End State

- QE-7726 has a comment recording "Automatic Copilot code review: not available" with the evidence.
- `.github/copilot-instructions.md` has a **Pre-PR Copilot Review** section that says when the review is required, how to run it, and how to handle findings.
- Three `.github/instructions/*.instructions.md` files with `applyTo` front matter are used by local reviews (and by any future automatic review).
- New PRs open with a template that includes the "Local Copilot review completed" checkbox.

---

## What We're NOT Doing

- No `master` ruleset and no automatic Copilot review request (not available).
- No changes to `app.py`, templates, `scripts/`, tests, or workflows. Existing `%`-formatted SQL is not fixed here.
- No CI enforcement of the checkbox.
- No changes to org Copilot seats or policies.

---

## Implementation Approach

**Approaches considered (decided 2026-12-18):**
1. Docs only: a section in `copilot-instructions.md`. Smallest, but the always-on file carries the review rules on every request. Rejected.
2. Docs plus path-scoped review-rule files. The rules load only for matching files and carry over to automatic review if seats arrive later.
3. **Option 2 plus a minimal PR template checkbox (chosen).** Makes the step visible on every PR. Adds about 15–30 minutes over option 2.

**Decisions:** a minimal template (summary plus checkbox only); one rule topic per instructions file; the availability decision is recorded as a Jira comment.

---

## Phase 1: Record the Availability Decision on QE-7726

No files change.

### Steps
- [x] Post the comment:
  ```powershell
  acli jira workitem comment create --key QE-7726 --body "Availability decision: automatic Copilot code review is NOT available on Accruent/robotframework-historic. Evidence: Accruent org Copilot Business has 0 seats (seat_management_setting=unconfigured); Fortive/Accruent-Hub Copilot licenses cannot be used in the Accruent org; QE-7681 closed CRAB onboarding for this repo as not viable. Proceeding with the ticket's 'If no' path: a documented pre-PR local Copilot review."
  ```
  Expected: a success message with the comment ID.
- [x] Check it: `acli jira workitem view QE-7726 --fields comment`
  Expected: the new comment is the latest one.

### Success Criteria
- [x] Acceptance criterion 1 (decision recorded on the ticket) is met.

---

## Phase 2: Add Path-Scoped Review Rules

### Changes Required

Each file starts with YAML front matter that has `applyTo` and a one-line `description`. Each lists 3–5 concise "Flag when / Accept when" rules.

**File:** `.github/instructions/sql-parameterization.instructions.md` (new)
- [x] `applyTo: "robotframework_historic/**/*.py,scripts/**/*.py"`
- [x] Flag: SQL built with `%` formatting, `.format()`, f-strings, or concatenation that includes request, session, or user-supplied values. Accept: `cursor.execute(sql, params)` with `%s` placeholders (example `app.py:56`).
- [x] Note: identifiers (database and table names) can't be parameterized. Require allow-list or format validation before they are interpolated.

**File:** `.github/instructions/lead-route-guards.instructions.md` (new)
- [x] `applyTo: "robotframework_historic/app.py,robotframework_historic/templates/**/*.html"`
- [x] Flag: a new or changed route that creates users or projects, or deletes runs or projects, without `if session.get('role') != 'lead': return 'Forbidden', 403` as its first statement. Also flag guards that check `== 'viewer'` or only check whether a session exists.
- [x] Flag: Lead-only UI controls not wrapped in `{% if session.get('role') == 'lead' %}` (example `templates/deleconf.html:58`). Remind reviewers that a template guard never replaces the route guard.

**File:** `.github/instructions/jinja-autoescape.instructions.md` (new)
- [x] `applyTo: "robotframework_historic/templates/**/*.html,robotframework_historic/app.py"`
- [x] Flag: `|safe`, `Markup(`, `render_template_string`, `{% autoescape false %}`, `jinja_env.autoescape` changes, or templates with extensions other than `.html` that render user data.
- [x] Accept: relying on Flask's default autoescape for `.html`.

### Steps
- [x] Check the front matter: `Select-String -Path .github\instructions\*.instructions.md -Pattern '^applyTo:'`
  Expected: 3 matches, one per file.
- [x] Check that each glob matches real files: `Get-ChildItem robotframework_historic\templates\*.html, robotframework_historic\app.py, scripts\*.py | Measure-Object`
  Expected: Count > 0.
- [x] Commit: `docs(QE-7726): add path-scoped Copilot review instructions`

### Success Criteria
#### Automated Verification
- [x] The three files exist, and each has `applyTo` and `description` front matter.
#### Manual Verification
- [x] In VS Code, open `app.py`, then open Copilot Chat → References. The SQL and guard instruction files are listed as applied. (Verified 2026-12-18: all three rule files matched app.py. Agent chats load only names and descriptions, so the review prompt now says to read the files.)

---

## Phase 3: Document the Pre-PR Review and Add the PR Template

### Changes Required

**File:** `.github/copilot-instructions.md`
- [x] Add a `## Pre-PR Copilot Review (Required)` section after `## Testing Conventions`. It covers:
  - Why: automatic review isn't available in the Accruent org (link QE-7726).
  - When: before opening or updating any PR that changes `robotframework_historic/`, `scripts/`, or `.github/workflows/`.
  - How: VS Code Copilot Chat "Review changes" (Source Control → Copilot review) on the branch diff against `master`, **or** Copilot CLI `/review`. Both use the Accruent-Hub/Fortive license.
  - Rules applied: list the three `.github/instructions/` files.
  - Findings: fix them, or explain the dismissal in the PR description. Then tick the template checkbox.
- [x] Add one bullet to `## Codebase Conventions` saying that path-scoped review rules live in `.github/instructions/`.

**File:** `.github/pull_request_template.md` (new, ≤15 lines)
- [x] `## Summary` (Jira key and what changed)
- [x] `## Checklist` with one item: `- [x] Local Copilot review completed and findings addressed (see .github/copilot-instructions.md → Pre-PR Copilot Review)`

### Steps
- [x] `Select-String -Path .github\copilot-instructions.md -Pattern 'Pre-PR Copilot Review'`
  Expected: at least 1 match.
- [x] Commit: `docs(QE-7726): document pre-PR Copilot review and add PR template`

### Success Criteria
- [x] Acceptance criterion 2 (the manual review step is documented) is met.

---

## Phase 4: Dogfood on the QE-7726 PR

### Steps
- [x] Run a local Copilot review of this branch using the new section. Record what it found in the PR description.
- [x] `gh auth switch -u neiljhowell`; push; `gh pr create --base master --fill-first`. Then edit the body in the browser so the template appears. (The template is read from the default branch, so on this first PR paste it in by hand.)
- [x] Check that `PR Build Check / build-and-smoke` and the `CodeQL` checks pass: `gh pr checks`
  Expected: all `pass`.
- [x] `gh auth switch -u Neil-Howell_fortive`
- [x] After merge: open a new PR (or a draft) and confirm the template fills in automatically.

### Success Criteria
- [x] The PR merges with green checks, and the next PR shows the template checkbox.

---

## Testing Strategy
- Docs and config only. No pytest changes. The existing `build-and-smoke` and CodeQL PR checks run as regression.
- Instructions: front-matter `Select-String` checks, plus a manual VS Code References check.
- Template: confirmed on the first PR after merge.

## Review Focus
1. **`applyTo` globs that match nothing** (wrong path or separator): the rules silently never load. Check with the Phase 2 References check.
2. **Rules too broad:** flagging identifier interpolation (`USE %s`, DB create/drop) with no allow-list guidance causes noisy reviews.
3. **Template vs. Dependabot:** Dependabot PRs ignore the template. This is expected and needs no action.
4. **Duplicate content:** keep the guard pattern defined once in `copilot-instructions.md`, and have the instructions files reference it instead of restating the whole auth model.
5. **First PR has no template:** GitHub reads the template from the default branch, so it only takes effect after merge.

## Risks
- The manual step isn't enforced and relies on contributor discipline. The checkbox only makes it visible.
- Local reviews use the Fortive Copilot license (premium requests). Cost is per user.
- Account switching: Accruent-org push and PR commands need `neiljhowell`.

## External Dependencies
- `acli` with QE Jira access (Phase 1).
- gh CLI as `neiljhowell` for push and PR.
- A VS Code Copilot Chat or Copilot CLI license (Fortive) for local reviews.

## References
- Research: `.context/domains/security/research/archive/2026-12-18-copilot-code-review.md`
- Prior plan format: `.context/domains/security/plans/archive/2026-12-18-secret-scanning-codeql-enablement.md`
- Related: QE-7681 (CRAB, closed as not viable for Accruent org), QE-7724 (SQL formatting inventory)
