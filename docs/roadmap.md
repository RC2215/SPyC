# Roadmap

The order in which SPyC v1 is built. Each task is one branch and one pull request, built from the spec sections it
names; the spec's examples for those sections become the task's tests. A task is done when the definition of done in
[CLAUDE.md](../CLAUDE.md) holds.

Sizes are in sessions of about one hour of RC2215's time (planning, review and running it): **S** one session,
**M** two or three, **L** four or five.

## M1: Python level, end to end

Goal: `spyc run --commands steps.txt tests/scripts/loop.py` in the Docker image steps the script line by line with
`pystep`, across calls, generators and exceptions, and prints the Python, Call stack and Output panes.

| # | Branch | Task | Specs | Size |
|---|---|---|---|---|
| 1 | `claude/scaffolding` | `pyproject.toml` (PEP 621, poetry-core), the `rc_spyc` package with `exceptions.py` and `py.typed`, pre-commit (ruff, mypy, poetry checks), pytest, `CHANGELOG.md`, `tests/scripts/loop.py`, workflows `pre-commit.yaml` and the `unit` job of `tests.yaml` | [packaging: repository layout, CI](specs/packaging.md#repository-layout) | M |
| 2 | `claude/docker-image` | `Dockerfile`, and the `gdb` job of `tests.yaml` that builds and caches it and runs `pytest -m gdb`. Includes two open checks: do GitHub-hosted runners give hardware watchpoints inside Docker, and is `--cap-add=SYS_PTRACE` still needed | [packaging: Docker image, CI](specs/packaging.md#docker-image) | L |
| 3 | `claude/launcher` | `spyc run` and `spyc --version` up to the target query and the build checks, with a fake target in unit tests | [packaging: launcher](specs/packaging.md#launcher) | M |
| 4 | `claude/cases-generator` | `_cases_gen.py`, `_cases_cache.py` and `_prepare.py`: the metadata file, its cache and the Docker build step | [cases: generation, metadata file, C line mapping](specs/cases.md#generation) | L |
| 5 | `claude/cases-loader` | `Cases` in `rc_spyc/gdb/cases.py`: names, stack effects, source lines, prologue lines, compiled-out lines | [cases: stack effect, interface](specs/cases.md#interface) | M |
| 6 | `claude/gdb-session` | `execvp` into gdb, `session.json`, the private directory, the pty and its reader process, `rc_spyc.gdb.main()`, the program's exit | [packaging: spyc run](specs/packaging.md#spyc-run), [stepping: start](specs/stepping.md#start) | L |
| 7 | `claude/tracker-instructions` | Tracker start, the instruction watchpoint, the prologue-line filter, re-dispatch, `next_instruction()` in one frame | [tracker: start, why an access watchpoint, instruction starts](specs/tracker.md#start) | L |
| 8 | `claude/tracker-frames` | The frame watchpoint, its condition and `$spyc_left`, generators, imports, `resync()`, `ProgramExited`, the main thread only | [tracker: frame changes, imports, interface](specs/tracker.md#frame-changes) | L |
| 9 | `claude/frame-reader` | `FrameReader`: location and line table with the handler rule, locals, the mixed call stack | [frames: reading a frame, locals, mixed call stack](specs/frames.md#reading-a-frame) | M |
| 10 | `claude/render-python` | The state dataclasses and the renderer's Python, Call stack and Output panes, narrow layout, colors and `NO_COLOR` | [state-and-render](specs/state-and-render.md), [screens: pystep](specs/screens.md#pystep) | M |
| 11 | `claude/pystep` | `Session`, `commands.py`, `pystep`, `--commands`, the empty-line repeat, the exit screen | [stepping: session, pystep](specs/stepping.md#session) | M |

## M2: the bytecode and C levels

Goal: `opstep`, `cstep`, `cdive`, `pyreturn`, `pybreak` and `pycontinue` work on the test scripts, with the
Bytecode, C and Value stack panes as in [screens.md](specs/screens.md).

| # | Branch | Task | Specs | Size |
|---|---|---|---|---|
| 12 | `claude/line-instructions` | The instructions of a line: caches, `EXTENDED_ARG`, arguments, "specialized from", instrumented opcodes | [frames: instructions of a line](specs/frames.md#instructions-of-a-line) | M |
| 13 | `claude/value-stack` | Decoding `_PyStackRef`, the reprs, and `StackLabels` | [frames: value stack, labels, reprs](specs/frames.md#value-stack) | L |
| 14 | `claude/opstep` | `opstep`, and the Bytecode and Value stack panes | [stepping: opstep](specs/stepping.md#opstep), [screens: opstep](specs/screens.md#opstep) | M |
| 15 | `claude/c-pane` | The C pane in the eval loop: the `bytecodes.c` lines, the micro-op chain, dim lines, `spyc generated` | [state-and-render: C](specs/state-and-render.md#c) | M |
| 16 | `claude/cstep` | The C line step, `cstep`, running freely from the `c` level | [stepping: C line steps, cstep, running freely](specs/stepping.md#c-line-steps) | L |
| 17 | `claude/cdive` | `cdive` for other instructions, the plumbing list, the step limit | [stepping: other instructions](specs/stepping.md#other-instructions) | M |
| 18 | `claude/cdive-calls` | `cdive` on calls: the callable, the entry points, Python callees | [stepping: CALL instructions](specs/stepping.md#call-instructions) | M |
| 19 | `claude/pyreturn` | `pyreturn`, the C function pane, the wide layout | [stepping: pyreturn](specs/stepping.md#pyreturn), [screens: cdive](specs/screens.md#cdive) | M |
| 20 | `claude/breakpoints` | The agent, `pybreak` (add, remove, list) | [breakpoints: the agent, setting and clearing](specs/breakpoints.md#the-agent) | L |
| 21 | `claude/pycontinue` | `pycontinue` at native speed | [breakpoints: pycontinue](specs/breakpoints.md#pycontinue) | M |
| 22 | `claude/break-option` | `spyc run --break LINE`: start at a line | [stepping: start](specs/stepping.md#start) | S |
| 23 | `claude/pane-commands` | `spyc show`, `spyc hide`, `output`, and a redraw after gdb's own commands that move the process | [stepping: commands](specs/stepping.md#commands), [state-and-render: panes](specs/state-and-render.md#panes) | S |

## M3: explanations

Goal: every instruction of the build, the common micro-ops, macros and C functions, and the concepts have a checked
explanation.

| # | Branch | Task | Specs | Size |
|---|---|---|---|---|
| 24 | `claude/explanations-checks` | `explain.py`, the file schema, the schema, symbol, evidence, coverage and review checks, `tools/explanations/inventory.py` and `show.py` | [explanations: file, checks, interface](specs/explanations.md#file) | M |
| 25 | `claude/explanations-style` | The first ten entries, for RC2215 to set the style | [explanations: form, writing and review](specs/explanations.md#form) | M |
| 26 | `claude/explanations-reach` | The corpus, `landings.py`, and the reach check | [explanations: what is covered, checks](specs/explanations.md#what-is-covered) | M |
| 27 | `claude/explanations-batch-N` | About nine batches of 30 entries, each with its two reviews | [explanations: writing and review](specs/explanations.md#writing-and-review) | M each |

## M4: release 0.1.0

Goal: SPyC works outside Docker too, and is published.

| # | Branch | Task | Specs | Size |
|---|---|---|---|---|
| 28 | `claude/spyc-check` | `spyc check`, the 11 checks | [packaging: spyc check](specs/packaging.md#spyc-check) | M |
| 29 | `claude/run-code-option` | `spyc run -c CODE` | [packaging: launcher](specs/packaging.md#launcher) | S |
| 30 | `claude/readme` | The README in the layout of [style.md](style.md#docs), with the `spyc` shell alias for the Docker image, the limits (stdin, threads, only the script file is stepped, deep C recursion at `-O0`, the monitoring tool id, `cd`, `sys.argv[0]` with `-c`) and the SPyC to CPython table | [design: release](design.md#release) | M |
| 31 | `claude/publish` | `publish.yaml` with trusted publishing. RC2215 sets up the PyPI project and the `pypi` environment | [packaging: CI, release](specs/packaging.md#release) | S |
| 32 | `claude/release-0.1.0` | `CHANGELOG.md` for 0.1.0, the version, then RC2215 tags `v0.1.0` | [design: release](design.md#release) | S |

## Order and dependencies

- Tasks 1 and 2 come first: every gdb task needs the image to run its integration tests.
- In M1, tasks 3 to 5 can be built in any order; 6 needs 3 and 4; 7 needs 5 and 6; 8 to 11 follow in order.
- M2 needs M1. Within it, 12 to 15 build the bytecode level, 16 to 19 the C level, 20 to 22 breakpoints.
- M3 needs the C level (task 17) for the corpus landings; task 24 can start any time after task 5.
- `spyc check` (task 28) waits for M4: inside the Docker image every requirement is already met, so it serves only
  users with their own build, who come with the PyPI release.
- Totals, at the sizes above: M1 about 37 sessions, M2 about 33, M3 about 30, M4 about 9. At one session a day,
  v0.1.0 is about five months away.

## Keeping the design current

A task that finds a spec wrong fixes the spec in the same pull request, before the code. A change to the
architecture, the scope or a decision updates [design.md](design.md) first, as CLAUDE.md requires.
