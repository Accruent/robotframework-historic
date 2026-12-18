---
applyTo: "robotframework_historic/templates/**/*.html,robotframework_historic/app.py"
description: "Flag changes that bypass or disable Jinja autoescaping for rendered data."
---

# Jinja Autoescape Review Rules

- **Flag when** a template uses `|safe` or code uses `Markup(` on data that may come from users, test results, or the database.
- **Flag when** code introduces `render_template_string`, `{% autoescape false %}`, or changes `jinja_env.autoescape`.
- **Flag when** a template with an extension other than `.html` renders user or test-result data (Flask only autoescapes `.html`, `.htm`, `.xml`, `.xhtml`, `.svg`).
- **Accept when** `.html` templates rely on Flask's default autoescaping with plain `{{ value }}` output.
