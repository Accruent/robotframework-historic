---
date: 2026-12-22
author: Neil Howell
domain: security
jira: QE-7727
research: .context/domains/security/research/archive/2026-12-22-full-repo-code-review.md
status: complete
phases: 4
---

# QE-7727: Full-Repo Code Quality and Security Review — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan phase by phase. Steps use checkbox (`- [ ]`) syntax for tracking.

## Overview
Turn the completed research into the ticket deliverables. Post a severity-rated findings table on QE-7727. Create one linked follow-up ticket for each Medium+ cluster that QE-7729, QE-7718 and QE-7719 don't already cover. Ship the public-repo documentation sweep (already edited in this worktree) and archive the docs in one PR. Application code, templates, scripts and tests are not changed.

---

## Current State Analysis

*(Full details, with `file:line` references, are in the research artifact.)*

- There are 20 routes in `robotframework_historic/app.py`. Six are Lead-guarded. The three comment-write POSTs (`/<db>/tmetrics`, `/<db>/tmetrics/<eid>`, `/<db>/failures/<eid>`) have no guard.
- 14 `cursor.execute` calls format request values into SQL, and `use_db()` formats the URL `db` segment. QE-7729 [Ready] already covers both.
- Destructive deletes run on GET. There is no CSRF protection.
- `/register` overwrites the Lead's session name and email with the new user's. `login()` calls `len()` on a `None` result.
- Production ingress serves plain HTTP. The `secret_key` is regenerated on every start. The CLI has default DB credentials.
- The CDN libraries (jQuery, Bootstrap, DataTables, JSZip) have known CVEs, and none have SRI attributes.
- Outside this repo: anyone with the shared service-account credential can build and configure the Jenkins "Delete History Pipeline". The "Add Test Run Comment" pipeline puts `params.comment` straight into a shell command.
- The research found no XSS sinks, no CodeQL alerts and no vulnerable pip dependencies.
- The worktree has uncommitted placeholder edits in 9 archived `.context` docs and `docs/RELEASE.md` (research §11), plus the untracked research doc.

---

## Desired End State

- QE-7727 has one findings comment: a severity table grouped as Security / Simplification / Duplication / Dead code, where each row has a severity, `file:line` and a follow-up key.
- Every Medium+ finding maps to a ticket: an existing one (QE-7729, QE-7718, QE-7719) or a new QE ticket linked to QE-7727 with "relates to".
- A merged PR contains the doc sweep and the research and plan docs, moved to `archive/`.
- No changes under `robotframework_historic/`, `scripts/`, `tests/`, or in workflows or config.

---

## What We're NOT Doing

- Fixing any finding (the ticket forbids code changes).
- Filing a duplicate of QE-7729 (SQL parameterization / `db` allow-list) or of the MySQL upgrade tickets.
- Putting the Jenkins account name, Vault path, server IP or shell-injection payload in the repo. These go in Jira only.
- Rewriting git history to remove the old infrastructure values (research §11 notes they remain in history).
- Changing the CI registry host or the nav-bar tool links.

---

## Implementation Approach

**Approaches considered (decided 2026-12-22):**
1. **A Jira findings comment plus one follow-up ticket per Medium+ cluster (chosen).** Meets the acceptance criteria directly and keeps sensitive details out of the public repo.
2. A findings document committed to the repo. Rejected because it would publish unfixed vulnerabilities in a public repo.
3. An epic with one sub-task per finding. Rejected: too many tickets, and sub-tasks don't suit the out-of-repo Jenkins items.

**Decisions:**
- Use the research severity scale (High / Medium / Low / Info).
- Lows are folded into the closest Medium follow-up. Info items are listed only.
- The out-of-repo Jenkins findings (F6, F7) get QE tickets linked to QE-7727. They go under epic QE-7638 "2027 QE Admin Work" and are assigned to Neil Howell, who has Jenkins admin and Roomba merge access.
- Comment writes are Lead-only (decided 2026-12-22). Viewers and unauthenticated users get 403.

---

## Phase 1: Create the Follow-up Tickets

No files change. Each ticket gets a Context section, a Scope section with `file:line` references from the research, Acceptance Criteria, and the note "Must work on MySQL 5.7, 8.0 and 8.4". Don't include secrets in any ticket. For the Jenkins tickets, refer to the details already on QE-7727.

| ID | Severity | Summary (prefix `robotframework-historic:` for in-repo tickets) | Folds in (Low) |
|---|---|---|---|
| F1 | High | Restrict Test_Comment writes (3 POST routes) to Lead only (`!= 'lead'` → 403) and hide the comment form for non-Leads | refactor the 3× duplicated comment-update block |
| F2 | Medium | Convert project/execution deletes to POST with CSRF protection | — |
| F3 | Medium | `/register` must not overwrite the Lead session; handle `None` user in `login()` | — |
| F4 | Medium | Enable TLS on the ingress and persist `SECRET_KEY` from env/k8s secret | default CLI creds in `args.py`; `-p` on Dockerfile cmdline |
| F5 | Medium | Upgrade CDN jQuery/Bootstrap/DataTables/JSZip and add SRI | consolidate head/nav into a base template (Info, optional) |
| F6 | Medium | Restrict who can build/configure Jenkins "QE RFhistoric - Delete History Pipeline" | disable/remove the legacy disabled job |
| F7 | Medium | Fix shell injection in Jenkins "Add Test Run Comment" (Roomba `test_run_comments_pipeline.groovy`) | `TrustServerCertificate=yes`; hard-coded server IP/login |

### Steps
- [x] For each of F1–F7, create the ticket (note: QE requires a component, so tickets were created via `--from-json` with component Overhead, then `acli jira workitem assign`):
  ```powershell
  acli jira workitem create --project QE --type Story --summary "<summary>" --description-file <tmp-desc.md> --assignee "@me"
  ```
  Expected: the new key is printed. For F6 and F7, add `--parent QE-7638` (epic "2027 QE Admin Work"). Record F→key in the session, not in the repo.
- [x] Link each one: `acli jira workitem link create --type Relates --out <new-key> --in QE-7727`
  Expected: success.
- [x] Check: `acli jira workitem view QE-7727 --fields issuelinks`
  Expected: 7 new "relates to" links, plus the existing QE-7729 link (add one if it's missing).
- [x] Delete the temporary description files.

### Success Criteria
- [x] Every Medium+ finding maps to a ticket key (new or existing).

---

## Phase 2: Post the Findings Comment on QE-7727

### Steps
- [x] Write the comment body in a temp file with these sections:
  1. The severity scale (the research Decisions §2 table).
  2. **Security:** SQL formatting / `use_db` → High → QE-7729. Unauthenticated comment writes → High → F1. GET deletes / no CSRF → Medium → F2. Register session overwrite → Medium → F3. Plain-HTTP ingress → Medium → F4. CDN CVEs → Medium → F5. Jenkins delete job → Medium → F6. Jenkins comment job injection → Medium → F7. Then the Lows: `login` `None`, `secret_key`, default creds, `dashboard.html:338,368` JS literals, comment-job TLS flag.
  3. **MySQL upgrade overlap:** compose pin / sql-mode, aggregates without GROUP BY, `auth_plugin`, `utf8` charset, unquoted identifiers, `/newdb` DDL charset → QE-7718 / QE-7719 (research §9). Recommend a 5.7/8.0/8.4 CI matrix.
  4. **Simplification / Duplication / Dead code (Info):** no base template; `flaky()` manual `one`..`five`; commented code at `app.py:46,514-518,598-599`; `add_db()` `print(str(e))`; `dashboard()` queries without `LIMIT`; README "supports html tags" claim vs escaped rendering.
  5. **Clean results:** no `|safe`/`Markup`, CodeQL 0 alerts, `pip-audit` clean.
  6. **Doc sweep:** files sanitized, values remain in git history.
- [x] Post it (as ADF so tables render): `acli jira workitem comment create --key QE-7727 --body-file <tmp>`
  Expected: the comment ID is printed.
- [x] Check: `acli jira workitem view QE-7727 --fields comment`
  Expected: the latest comment has every F-key and QE-7729.

### Success Criteria
- [x] Acceptance criterion 1 (findings documented on the ticket) is met.

---

## Phase 3: Doc-Sweep PR

### Steps
- [x] Re-scan for leftover infrastructure values: use `git grep -nI` across `.context` and `docs` with each real hostname/context from the research (pattern kept local, not committed).
  Expected: no matches.
- [x] Check no production code is in the diff: `git --no-pager diff --name-only master -- robotframework_historic scripts tests .github`
  Expected: empty.
- [x] Commit: `docs(QE-7727): replace internal infrastructure details with placeholders`, then add the research and this plan.
- [x] Run the pre-PR Copilot review. It's documented as not required here because no `robotframework_historic/`, `scripts/` or workflow files changed. Note that in the PR.
- [x] `gh auth switch -u neiljhowell`; push; `gh pr create --base master` using `.github/pull_request_template.md`; `gh auth switch -u Neil-Howell_fortive`.
- [x] `gh pr checks`
  Expected: `lint`, `build-and-smoke` and CodeQL all pass.

### Success Criteria
- [ ] The PR merges with only doc files changed.

---

## Phase 4: Archive and Close

### Steps
- [x] Set `status: complete` and move the research and plan into `.context/domains/security/{research,plans}/archive/` (folded into the doc-sweep PR, since both are docs-only).
- [ ] Transition QE-7727 to Done after confirming that all 7 follow-ups and the comment exist.

---

## Testing Strategy
- No code changes, so there are no new tests. The existing PR checks (`lint`, `build-and-smoke`, CodeQL) act as regression.
- Verification is through Jira: `acli ... view` checks for links and comments, and `git diff --name-only` proves no code changed.

## Review Focus
1. **Leaking sensitive details:** the Jenkins account, Vault path, IP or payload must never end up in a public commit or a PR body.
2. **Duplicate tickets:** don't create a ticket that overlaps QE-7729, QE-7718 or QE-7719.
3. **Link direction:** `acli link create` reverses `--out`/`--in` for directional types. "Relates" is symmetric, but still check with `view`.
4. **Missing Lows:** each Low must appear in the comment, either folded into a ticket or listed.
5. **Code slipping into the PR:** the diff must contain only docs.

## Risks
- The old infrastructure values stay in public git history (accepted; no history rewrite).

## External Dependencies
- `acli` with QE Jira write access.
- gh as `neiljhowell` to push and open the PR.
- Neil Howell owns F6 (Jenkins admin) and F7 (Roomba repo merge access).

## References
- Research: `.context/domains/security/research/archive/2026-12-22-full-repo-code-review.md`
- Prior plan format: `.context/domains/security/plans/archive/2026-12-18-copilot-code-review.md`
- Related: QE-7729 (SQL parameterization), QE-7716/QE-7718/QE-7719 (MySQL upgrade), QE-7724/7725/7726 (prerequisites)
