# Changelog

One line per change: date, the project that taught it, what changed in the kit, and why.

- 2026-12-21, baseline: kit built from *Optimized Development with AI* (Edition 1) and the *ForgeCommand 1.0 After Action Report*. Hook, state budgets, decision register, lane tools, overnight kit, templates, seven skills, Claude Code and Codex adapters, lighter Gemini and local adapters, weekly GitLab pipeline.
- 2026-12-21, ForgeCommand: `templates/product-repo/tests/test_neutrality.py` is now a `unittest.TestCase`. The old plain function ran under pytest but `unittest discover` skipped it silently ("NO TESTS RAN"), so projects using unittest had no name check. It now skips with a reason when no names are stored. `tests/test_templates.py` runs it under both runners.
