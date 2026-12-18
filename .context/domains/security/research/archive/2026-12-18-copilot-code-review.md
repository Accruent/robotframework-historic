---
date: 2026-12-18
author: Neil Howell
domain: security
jira: QE-7726
scope: ".github/copilot-instructions.md, .github/workflows/*.yml, robotframework_historic/app.py, robotframework_historic/templates/*.html, GitHub repo rulesets, Accruent org Copilot settings"
status: complete
---

# Research: RF Historic Copilot Code Review
## Jira: QE-7726 — robotframework-historic: Automatic Copilot code review (or documented manual review)

### Research Question
What do we need to know to fix QE-7726? Specifically: whether Copilot code review is available to this repo, the current branch rules on `master`, where review instructions would live, and the code patterns the review rules would cover (parameterized SQL, lead-role route guards, Jinja autoescape).

### Summary
`Accruent/robotframework-historic` is public, with default branch `master`. It has no rulesets and no classic branch protection, so nothing requests reviews automatically. The last five PRs (#172–#176) show no reviews from anyone. The `Accruent` org has a Copilot **Business** plan, but **0 seats** are assigned, `seat_management_setting` is `unconfigured`, and `platform_chat` is `enabled`. `neiljhowell` has repo `admin` and can create rulesets. `Neil-Howell_fortive` gets 404 on rulesets and branch-protection reads. `.github/` has one repo-wide `copilot-instructions.md` and no `.github/instructions/` folder. In the code, all six lead-only route guards use `session.get('role') != 'lead'`. `app.py` mixes parameterized SQL with `%`-formatted SQL. No template uses `|safe`, `Markup`, `render_template_string`, or `autoescape` overrides.

---

### Detailed Findings

#### 1. Ticket Context (from Jira)
- Status: Develop.
- Scope: confirm whether the Accruent org allows Copilot code review on this repo. If it does, add a `master` ruleset that requests an automatic Copilot review, plus `.github/instructions/*.instructions.md` review rules for parameterized SQL, lead-role route guards, and Jinja autoescape. If it does not, document a required pre-PR local Copilot review step in `.github/copilot-instructions.md`.
- Acceptance criteria: the availability decision is recorded on the ticket. New PRs either get an automatic Copilot review, or the manual review step is documented.

#### 2. Repository Rules and Review History (GitHub API, 2026-12-18)
- `GET repos/.../rulesets` → `[]`. `GET repos/.../rules/branches/master` → `[]`.
- `GET repos/.../branches/master/protection` → `404` (no classic protection).
- `neiljhowell` permissions: `admin, maintain, push, triage, pull` all `true`. As `Neil-Howell_fortive`, rulesets return `[]` and protection returns `404 Not Found`.
- `gh pr list --state all -L 5`: PRs #172–#176 have empty `reviews` arrays.

#### 3. Org Copilot Settings (`GET orgs/Accruent/copilot/billing`, as `neiljhowell`)
- `plan_type: business`, `seat_breakdown.total: 0`, `active_this_cycle: 0`.
- `seat_management_setting: unconfigured`, `ide_chat: unconfigured`, `cli: unconfigured`, `platform_chat: enabled`, `public_code_suggestions: block`.
- The `Neil-Howell_fortive` token can't read this endpoint (needs `admin:org` scope).
- The repo belongs to the `Accruent` org (account `neiljhowell`). The Accruent-Hub repos use `Neil-Howell_fortive`. The two orgs' Copilot licensing is separate.

#### 3a. Prior Evidence — QE-7681 (CRAB onboarding, Done)
- QE-7681 "Onboard QE repositories to CRAB automated pull request reviews" scoped `Accruent/robotframework-historic`, `robotframework-zoomba`, and `robotframework-historic-parser`, plus three Accruent-Hub repos.
- "Phase 6 blocker: Accruent org repos." The three Accruent-Hub repos were onboarded. Decision (Neil Howell): the three Accruent org repos were "closed as not viable at this time".
- Per Neil Howell (2026-12-18): Fortive/Accruent-Hub identities, and their Copilot licenses, can't be used in the `Accruent` org. That rules out both Copilot code review and CRAB there. The repo being public may be a factor, but this isn't confirmed.

#### 4. Existing Copilot Instructions — `.github/copilot-instructions.md`
- One repo-wide file covering the app overview, role table, auth model, route and template guard patterns, testing conventions, Docker Compose, and codebase conventions (CodeQL advanced setup, `.context/domains/{domain}/`).
- There is no `.github/instructions/` directory and no `*.instructions.md` with `applyTo` front matter.
- Copilot code review reads `copilot-instructions.md` and path-scoped `.github/instructions/*.instructions.md`.

#### 5. Workflows and Checks — `.github/workflows/`
- `pr-build.yml` (PR to `master`: compose smoke + pytest). `codeql.yml` (advanced CodeQL setup, Python + Actions). `build-and-publish.yml`. `release-drafter.yml`.
- None of these is a review step, and none is wired as a required status check, since no rules exist.

#### 6. Code Patterns the Review Rules Would Target — `robotframework_historic/`
- **Lead route guards:** `app.py:33, 39, 80, 101, 237, 243` use `if session.get('role') != 'lead':` (return 403). Template guard example: `templates/deleconf.html:58`.
- **SQL:** parameterized calls exist, for example `app.py:56` (`email=%s`, `(email,)`). `%`/f-string-built statements are listed in the QE-7724 research (`../../security/research/archive/2026-12-18-secret-scanning-codeql-enablement.md`, section 5): DB create/drop, comment updates, `Execution_Id` queries, `LIKE '%{name}%'`, and `USE %s`.
- **Jinja autoescape:** no matches for `|safe`, `Markup`, `render_template_string`, or `autoescape` in `robotframework_historic/`. Flask's default autoescape for `.html` templates applies.

---

### Code References
- `.github/copilot-instructions.md` - repo-wide Copilot instructions (auth model, guard patterns)
- `.github/workflows/pr-build.yml` - PR build/test workflow on `master`
- `.github/workflows/codeql.yml` - CodeQL advanced setup
- `robotframework_historic/app.py:33,39,80,101,237,243` - lead-role route guards
- `robotframework_historic/app.py:56` - parameterized SQL example
- `robotframework_historic/templates/deleconf.html:58` - template role guard

### Architecture Patterns
- Repo settings changes (security, rules) are made as `neiljhowell` (admin). The fortive account has read-only/no access.
- Copilot guidance lives in a single `.github/copilot-instructions.md`. There are no path-scoped instruction files yet.
- Research and planning docs go in `.context/domains/{domain}/research|plans/`, with completed docs moved to `archive/`.

### Constraints Discovered
- The org has a Copilot Business plan but no assigned seats. Copilot code review is billed against the PR author's (or requester's) Copilot license or premium requests, so with no seats it is unconfirmed whether automatic review can run.
- Only org owners (not `neiljhowell` as repo admin, by default) can change Copilot policies and seat assignment in the `Accruent` org.
- Rulesets need repo admin. The `Neil-Howell_fortive` token can't create or read them.
- Copilot code review only reads instructions files from the PR's base branch.

### Potential Approaches
- **Automatic:** a `master` branch ruleset with the "Automatically request Copilot code review" rule (UI or `gh api -X POST repos/.../rulesets` as `neiljhowell`), plus `.github/instructions/*.instructions.md` files with `applyTo` globs (`robotframework_historic/app.py`, `scripts/*.py`, `templates/*.html`).
- **Manual:** add a "pre-PR local Copilot review" section to `.github/copilot-instructions.md` (for example, VS Code "Review changes" or the Copilot CLI `/review`), using licenses from the Accruent-Hub org.
- **Hybrid:** add the instructions files regardless, since local reviews also use them, and add the ruleset only if org availability is confirmed.

### Availability Determination
- Automatic Copilot code review isn't available on this repo. The evidence is: 0 Accruent-org Copilot seats (section 3), Fortive identities can't be used in the `Accruent` org, and CRAB onboarding was closed as not viable (QE-7681). The ticket's "If no" branch applies: document a manual pre-PR review step in `.github/copilot-instructions.md`.

### Open Questions
- Is public visibility actually a factor, or is it only the org/identity separation? This is unconfirmed and doesn't change the outcome.
- Should the manual step also add `.github/instructions/*.instructions.md` review rules (used by local reviews), or only update `copilot-instructions.md`?
- Where is the availability decision recorded on QE-7726 (comment vs field)?
