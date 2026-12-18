---
applyTo: "robotframework_historic/app.py,robotframework_historic/templates/**/*.html"
description: "Flag Lead-only routes and UI controls missing the role guard defined in .github/copilot-instructions.md."
---

# Lead Route Guard Review Rules

Use the route and template guard patterns defined in `.github/copilot-instructions.md` (Auth Model).

- **Flag when** a new or changed route that creates users or projects, or deletes runs or projects, does not begin with the Lead route guard (`if session.get('role') != 'lead': return 'Forbidden', 403`) as its first statement.
- **Flag when** a guard checks `== 'viewer'` or only checks that a session exists; it must check `!= 'lead'` so unauthenticated and Viewer sessions are both blocked.
- **Flag when** Lead-only UI controls (New User, New Project, delete actions) are not wrapped in the Lead template guard (see `robotframework_historic/templates/deleconf.html:58`).
- **Flag when** a template guard is added without the matching route guard; a template guard never replaces the route guard.
- **Accept when** read-only dashboards, metrics, flaky reports, comparisons, and history routes have no guard; they are intentionally public.
