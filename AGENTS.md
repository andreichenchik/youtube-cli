# AGENTS.md

## Project Snapshot
- For project purpose and functional scope, use `README.md` as the source of truth.
- Keep implementation straightforward and easy to iterate on.

## Core Product Assumption
- This is a minimal pet project.
- Backward compatibility between versions is **not required**.
- When changing behavior, command shape, or internal structure, assume users will start from a fresh setup.
- Prefer clean design over compatibility shims and migration layers.

## Engineering Priorities
- Optimize for readability and maintainability.
- Favor small, focused modules and simple functions.
- Avoid over-engineering, unnecessary abstractions, and speculative extensibility.
- Keep dependencies minimal unless a new dependency clearly simplifies the code.

## CLI and UX Expectations
- Clear command names and help text over short aliases.
- Error messages should be explicit and actionable.
- JSON output should remain predictable for automation use.

## Code Change Guidelines
- Prefer direct refactors to remove complexity instead of preserving legacy paths.
- If a design can be simplified by removing old behavior, remove it.
- Keep service boundaries clear: parsing, transport, domain logic, and command handlers should stay separated.

## Quality Bar
- Run tests after meaningful changes.
- Add or update tests when behavior changes.
- Keep the codebase easy for a single maintainer to understand quickly.
