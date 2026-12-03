# Coding standards

Read at review time (`code-review`), not during implementation. Each source below is authoritative for its area; apply every rule in each. Skills are named, not linked: install them as described in `AGENTS.md` ("Working on aura with an agent"). `docs/standards/` holds aura's additions to them, which win where they differ.

- **Production code**: the `code-quality` skill (`code-quality/SKILL.md`). For code that runs on the device (`engine/`, `hardware/`, `packs/`), also the `embedded-python` skill (`embedded-python/SKILL.md`) and `docs/standards/embedded-python.md`.
- **Tests**: the `test-quality` skill (`test-quality/SKILL.md`), `test-quality/mocking-python.md` and `docs/standards/mocking-python.md`.
- **Comments and docstrings**: the `comments-backpressure` skill (`comments-backpressure/SKILL.md`) and `comments-backpressure/python-docstrings.md`.
- **Terms**: `GLOSSARY.md`. Use its canonical terms and flag the terms it says to avoid.
- **Design decisions**: `docs/adr/`. Flag code that departs from an accepted ADR.
- **Review notes**: the `pocock-sidecar` skill's `code-review.md`, which adds a check that the docs still agree with the change.

ruff (including docstring formatting, pytest style and checker-only imports), ruff format, import-linter, mypy, pylint's duplicate-code check, the section-banner comment check, the work-tracking reference check, actionlint and check-dependabot (which validates `.github/dependabot.yml`) run in pre-commit and in `scripts/check.sh` (which also runs pytest, and which CI runs). Skip what they enforce.
