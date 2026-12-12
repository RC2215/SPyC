# CLAUDE.md

Guidance for Claude when working on SPyC.

> **NEVER create a pull request unless the maintainer explicitly asks for one.**
> Commit to a branch, push the branch, and stop. Pushing a branch is never a request to open a PR.

## What SPyC is

SPyC is a terminal learning tool for the latest CPython on Linux, built on gdb, that mixes Python and C.
The user steps through their own Python script and zooms in level by level: the Python line, the bytecode
instruction that runs it, the C line, and the C function that does the work, with a short explanation at each step.

It is for Python developers who want to understand what happens beneath their Python code:
which instructions a line becomes, how the interpreter carries them out, and which C functions they call.
It is not a general-purpose C debugger and not a replacement for a Python debugger such as pdb.

## Source of truth

- [docs/design.md](docs/design.md) describes the architecture, the v1 scope and the settled decisions, each with its
  record in [docs/decisions/](docs/decisions/).
- Do not reopen a decision listed in its Decisions section unless it is strictly needed. If it is, raise it with
  the maintainer, explain why, and let the maintainer decide. Never change a decision on your own.
- A change that alters the architecture, the scope or a decision updates the design doc first, in the same PR.
- Anything listed as out of scope for v1 is not built, even partially, without an updated design doc.

## Workflow

- `main` is protected by convention. Never commit or push to it.
- Do not create a PR unless the maintainer explicitly asks for one (see the note at the top).
- One goal per branch and, when asked, one PR per goal. Keep PRs small and reviewable.
- Branch names are `claude/<short-task-description>`: lowercase, hyphen-separated, a few words that say what the task is,
  e.g. `claude/instruction-tracker`, `claude/value-stack-pane`. No ids, dates or random suffixes.
- The maintainer reviews and merges every PR. Never merge.
- Every code change comes with tests. A PR with red CI is not done.

### Commit messages

- A short subject line in sentence case, no trailing period, e.g. `Basic implementation`, `Add instruction tracker`.
- A body only when the reason is not obvious from the diff. Plain sentences, wrapped at 72.
- End with exactly one trailer, after a blank line, naming the model that did the work:
  `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`. No links: no `Claude-Session` URL, no generated-by lines.

### Pull requests

- Review first, squash later. Each major change goes in its own new commit, so the maintainer can review it on its own.
  Small corrections to a commit under review are amended into it.
- Once the maintainer approves, squash the branch into one commit and push with `--force-with-lease`.
  An approved PR holds exactly one commit, so the history on `main` reads one change at a time.
- The description covers only the changes, written as a developer would: what changed and why, and what to check.
- No attribution: no "Requested by" line, no project-thread link, no "Generated with Claude Code" footer.

## Working on a task

- **Plan bigger changes first.** A bigger change touches more than one module, the public API, the design doc
  or a dependency. Post a short plan and wait for the maintainer before writing code.
- **Stay in scope.** Do only what the task asks. No unrelated refactors, no extra features.
  Ask before adding a dependency.
- **When unsure, ask.** Ask the maintainer instead of guessing. Never guess CPython internals:
  check the CPython source at the exact tag of the supported build.
- **Tests first.** A feature starts with tests from its spec's examples, run and failing; a bug starts with a test
  that reproduces it. Never change a test to make it pass: change the code, unless the spec is wrong.
  Pure logic that decodes memory (`_PyStackRef`) or lays out screens also gets property-based tests with Hypothesis.
- **No `CHANGELOG.md` yet.** It is added with the first release (task 27 of the roadmap), in the
  [Keep a Changelog](https://keepachangelog.com) format. Until then, do not create or update one.
- **Definition of done:**
  - pre-commit and the unit tests pass, and the integration tests pass for any change to the gdb side.
    A skipped gdb test is not a pass: if gdb or the debug build is missing, say so.
  - The change is run for real, without the interactive UI:
    `spyc run --commands steps.txt tests/scripts/<script>.py` runs the commands in the file and prints each screen.
  - `/simplify` was run on the change after every update, before the push, and its findings were applied.
    A finding that was skipped is named in the report, with the reason.
  - The report is honest: what was verified, what was skipped, and what still fails.

## Commands

```bash
poetry install                         # set up the environment
poetry run pre-commit run --all-files  # ruff check, ruff format, mypy, poetry checks
poetry run pytest                      # unit tests
poetry run pytest --cov                # unit tests with the coverage gate, as CI runs them
poetry run pytest -m gdb               # integration tests, run inside the Docker image
```

Run pre-commit and the unit tests before every commit.

The repository starts with the docs only. Until the scaffolding task adds `pyproject.toml`, the pre-commit config
and `tests/`, these commands do not run yet: say so instead of working around them.

## Layout

Flat layout, no `src/`. The package folder at the repository root is `rc_spyc/`, the same as the import name
(`import rc_spyc`). The distribution is `rc-spyc` and the command is `spyc`. No folder or module is named `spyc`.
The product is written **SPyC** in prose.

The code runs in two different interpreters, and nothing of SPyC runs in the debugged CPython.
Keep the boundaries strict:

| Part | Runs in | May import |
|---|---|---|
| `rc_spyc/cli.py` (launcher, `spyc check`) | any Python, >= 3.10 | stdlib only |
| `rc_spyc/gdb/` | gdb's embedded Python, >= 3.10 | stdlib, `gdb`, CPython's `libpython.py`, `rc_spyc.exceptions`, Pygments if installed |

Pygments is optional: import it lazily and draw without colors when it is missing.
Never import `gdb` outside `rc_spyc/gdb/`: the module exists only inside a running gdb. Inside it, only the modules
that drive the process import `gdb` (`commands.py`, `stepping.py`, `tracker.py`, `breakpoints.py`, `frames.py`), and
`__init__.py` only inside `main()`. `cases.py`, `state.py`, `render.py` and `explain.py` never do, so the unit
tests import them without gdb: they raise `SpycException`, and `commands.py` turns it into `gdb.GdbError`.
Inside gdb, take opcode names and numbers from the generated bytecode metadata, never from gdb's own `dis`:
gdb's Python is not the debugged CPython.

## Style

The design principles and the Python, test, tooling and docs conventions are in [docs/style.md](docs/style.md):

@docs/style.md

## Licensing

SPyC is MIT. Do not commit CPython code (PSF license) to this repository, and do not ship it in the package.
The Docker image builds CPython from its own source, and data derived from CPython's source (the bytecode metadata)
is generated on the user's machine.
