---
name: "spyc-docs-sync"
description: "Use after every commit on the SPyC repository to check whether the design doc, specs, roadmap, README, CLAUDE.md or style.md need updating, and update them in a separate commit."
---

# Keep the SPyC docs in step with the code

Run this after every commit of a task on the SPyC repository, before pushing.
Not after its own docs commit: that commit only follows the code, so checking it again finds nothing new.
The goal: no document in the repository says something the code no longer does.

## 1. Collect what changed

- `git diff HEAD~1 HEAD --stat` and `git diff HEAD~1 HEAD` for the commit just made
  (or `git diff <base>...HEAD` for the whole branch, if several commits are new).
- List what changed in behaviour, not in lines: a new or renamed command, option, module, class, public function,
  file or folder, a dependency or tool, a CI job, a number that was measured, a limit, a decision.

## 2. Check each document against the change

For each item, search the docs for every mention (`grep -rn` on the name, the old name and the concept):

| Document | Check |
|---|---|
| `docs/design.md` | Goals, Zoom levels, Screen, Architecture, Components, Scope for v1 / v1.1, Testing, Release, Decisions |
| `docs/architecture.md` | The diagram, the flow of one command and the boundaries: every module, arrow and import rule matches the code |
| `docs/decisions/*.md` | The record of any decision the change touches: its consequences still hold. Never change the decision itself |
| `docs/specs/*.md` | The spec of the touched part: its Interface (names, signatures, return types), its Errors table, its Examples, and any measured numbers |
| `docs/specs/README.md` | The specs index and the spikes table |
| `docs/roadmap.md` | The task's row, the tasks that depend on it, Order and dependencies, the totals |
| `README.md` | Key Features, Requirements, Installation, Usage Example, the limits, the SPyC to CPython table: user-facing content only |
| `CLAUDE.md` | Commands, Layout and the import boundary table, Definition of done |
| `docs/style.md` | Tooling and CI, Tests, any rule the code now follows differently |
| `.claude/skills/*/SKILL.md` | Commands, paths, roadmap task numbers, spec section names and checks the skills name |

Also check:
- Every relative link and `#anchor` in the touched docs still resolves.
- Names in prose match the code exactly (command names, aliases, module paths, option names).
- Nothing listed as v1.1 or Out of scope was built, and nothing built is still listed as v1.1.

## 3. Decide, do not guess

- A doc that describes the old behaviour: update it.
- The code that contradicts a settled decision in design.md's Decisions section: do not edit the decision.
  Stop and ask the maintainer, explaining the conflict.
- A spec that was wrong and the code that is right: fix the spec, and say so in the report.
- Unsure whether something is user-facing (README) or internal (specs): ask.

## 4. Commit separately

- Put the doc updates in their own commit, after the task's commit, with a subject such as
  `Update the docs for <change>`. A small correction to a doc commit already under review is amended into it.
- Follow CLAUDE.md for the message: sentence case, no trailing period, the single `Co-Authored-By` trailer, no links.
- Run `poetry run pre-commit run --all-files` before committing.
- If nothing needs updating, make no commit.

## 5. Report

In the reply to the maintainer, add one short section: which documents were updated and why, or "Docs checked: no change needed".
Name anything left for the maintainer to decide.