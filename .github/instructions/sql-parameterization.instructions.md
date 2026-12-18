---
applyTo: "robotframework_historic/**/*.py,scripts/**/*.py"
description: "Flag SQL built from untrusted values; require parameterized queries and allow-listed identifiers."
---

# SQL Parameterization Review Rules

- **Flag when** SQL is built with `%` formatting, `.format()`, f-strings, or string concatenation that includes request, session, form, query-string, or other user-supplied values.
- **Accept when** values are passed separately as parameters: `cursor.execute(sql, params)` with `%s` placeholders (e.g. `robotframework_historic/app.py:56`, `curl.execute("SELECT * FROM TB_USERS WHERE email=%s",(email,))`).
- **Flag when** an identifier (database or table name, e.g. `USE %s`, `CREATE/DROP DATABASE`) is interpolated without prior allow-list or strict format validation (e.g. `^[A-Za-z0-9_]+$`).
- **Accept when** an interpolated identifier comes from a constant or has been validated against an allow-list or strict pattern before use. Identifiers cannot be parameterized, so do not demand placeholders for them.
