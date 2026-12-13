# Repository Audit

## Audit scope

This audit was performed against the current worktree and `HEAD` of
`/workspaces/XYZ` on 2026-12-12. It is read-only with respect to existing
files.

## Verified repository contents

- The repository has one tracked file: `README.md`.
- `README.md` contains only `# XYZ`.
- The worktree has no `code/` directory.
- The worktree has no `dataset/` directory.
- No problem statement, submission instructions, agent trace instructions,
  campaign briefs, media assets, SQLite databases, CSV files, or existing
  examples are present.
- `HEAD` is commit `7d936d4` (`Initial commit`) and contains only
  `README.md`.
- The repository has only the `main` branch and `origin/main`; no other
  branch supplies challenge artifacts.

## Repository-level conclusions

- No implementation source can be inspected because none exists.
- No challenge input schema or output contract can be derived from repository
  evidence.
- No dataset relationship, metric definition, eligibility rule, deadline,
  budget rule, or evaluation criterion can be verified.
- The repository is not currently sufficient to begin implementation.

## Required next repository evidence

The challenge artifacts must be supplied before Phase 2 or implementation.
At minimum, the repository needs the files named by the Phase 1
instructions, all source under `code/`, all files under `dataset/`, and any
SQLite databases or CSV files.
