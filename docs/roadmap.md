# Roadmap

The order in which SPyC v1 and v1.1 are built ([design: scope](design.md#scope-for-v1)). Each task is one branch and one pull request, built from the spec sections it
names; the spec's examples for those sections become the task's tests. A task is done when the definition of done in
[CLAUDE.md](../CLAUDE.md) holds.

Sizes are in sessions of about one hour of the maintainer's time (planning, review and running it): **S** one session,
**M** two or three, **L** four or five.

## M1: walking skeleton

Goal: `spyc run --commands steps.txt tests/scripts/loop.py` in the Docker image runs `opstep` and prints the
Bytecode, Value stack and C panes at each instruction, in the script's module frame. This is the first point where
SPyC shows what pdb cannot.

| # | Branch | Task | Specs | Size |
|---|---|---|---|---|
| 1 | `claude/scaffolding` | `pyproject.toml` (PEP 621, poetry-core), the `rc_spyc` package with `exceptions.py` and `py.typed`, pre-commit (ruff, mypy, poetry checks), pytest, `tests/scripts/loop.py`, workflows `pre-commit.yaml` and the `unit` job of `tests.yaml` on Python 3.10 to 3.15 | [packaging: repository layout, CI](specs/packaging.md#repository-layout) | M |
| 2 | `claude/docker-image` | `Dockerfile`, and the `gdb` job of `tests.yaml` that builds and caches it and runs `pytest -m gdb`. Includes two open checks: do GitHub-hosted runners give hardware watchpoints inside Docker, and is `--cap-add=SYS_PTRACE` still needed | [packaging: Docker image, CI](specs/packaging.md#docker-image) | L |
| 3 | `claude/gdb-session` | `spyc run` and `spyc --version` with the image's paths, `execvp` into gdb, `session.json`, the private directory, `rc_spyc.gdb.main()`, the program's exit, and `types-gdb` for mypy. The script's output goes to the terminal until task 12 | [packaging: launcher, spyc run](specs/packaging.md#launcher), [stepping: start](specs/stepping.md#start) | M |
| 4 | `claude/cases-generator` | `_cases_gen.py`, `_cases_cache.py` and `_prepare.py`: the metadata file, its cache and the Docker build step | [cases: generation, metadata file, C line mapping](specs/cases.md#generation) | L |
| 5 | `claude/cases-loader` | `Cases` in `rc_spyc/gdb/cases.py`: names, stack effects with the family head's, source lines, prologue lines, compiled-out lines | [cases: stack effect, interface](specs/cases.md#interface) | M |
| 6 | `claude/tracker-instructions` | Tracker start, the access watchpoint, the prologue-line filter, re-dispatch, `next_instruction()` in one frame | [tracker: start, why an access watchpoint, instruction starts](specs/tracker.md#start) | M |
| 7 | `claude/value-stack` | `FrameReader` for the module frame: location, the instructions of a line, decoding `_PyStackRef` with immortal and borrowed, with property-based tests, the reprs, and `StackLabels` | [frames: reading a frame, instructions of a line, value stack](specs/frames.md#reading-a-frame) | L |
| 8 | `claude/render-bytecode-c` | The state dataclasses and the renderer's Bytecode, Value stack and C panes, narrow layout with property-based tests, colors and `NO_COLOR`, dim lines, `spyc generated`, and `types-Pygments` for mypy | [state-and-render](specs/state-and-render.md), [screens: opstep](specs/screens.md#opstep) | M |
| 9 | `claude/opstep` | `Session`, `commands.py`, `opstep`, `--commands`, the empty-line repeat, the exit screen | [stepping: session, opstep](specs/stepping.md#session) | M |

## M2: following the script

Goal: v1's commands work across calls, generators, exceptions and imports: `pystep`, `pynext`, `pyfinish`, `cdive`
and `pyreturn`, with the Python, Call stack and Output panes.

| # | Branch | Task | Specs | Size |
|---|---|---|---|---|
| 10 | `claude/tracker-frames` | The frame watchpoint, its condition and `$spyc_left`, scopes, generators, imports, `resync()`, `ProgramExited`, the main thread only | [tracker: frame changes, imports, interface](specs/tracker.md#frame-changes) | L |
| 11 | `claude/frames-python` | The line table with the handler rule, locals, the mixed call stack from `tstate->current_frame` | [frames: line numbers, locals, mixed call stack](specs/frames.md#line-numbers) | M |
| 12 | `claude/python-panes` | The pty and its reader process, ANSI stripping, and the Python, Call stack and Output panes | [stepping: start](specs/stepping.md#start), [screens: pystep](specs/screens.md#pystep) | M |
| 13 | `claude/pystep` | `pystep` and the `python` level | [stepping: pystep](specs/stepping.md#pystep) | M |
| 14 | `claude/pynext-pyfinish` | `pynext` and `pyfinish` | [stepping: pynext, pyfinish](specs/stepping.md#pynext) | M |
| 15 | `claude/cdive` | `cdive` for other instructions, the plumbing list, the step limit, detecting the next instruction by its prologue line | [stepping: other instructions](specs/stepping.md#other-instructions) | M |
| 16 | `claude/cdive-calls` | `cdive` on calls: the callable, the entry points, Python callees | [stepping: CALL instructions](specs/stepping.md#call-instructions) | M |
| 17 | `claude/pyreturn` | `pyreturn` and the C function pane | [stepping: pyreturn](specs/stepping.md#pyreturn), [screens: cdive](specs/screens.md#cdive) | S |
| 18 | `claude/monitoring-spike` | Spike: local `sys.monitoring` PY_START, PY_RESUME, PY_RETURN, PY_YIELD and PY_UNWIND events through the agent instead of the frame watchpoint; measure library calls and `importlib.import_module`. The result updates [tracker.md](specs/tracker.md#performance) | [tracker: performance](specs/tracker.md#performance) | S |
| 19 | `claude/agent` | The agent, the line map, local LINE events set from gdb, normalizing an agent stop | [breakpoints: the agent, normalizing the stop](specs/breakpoints.md#the-agent) | M |
| 20 | `claude/pystep-fast-forward` | The `pystep` fast-forward | [stepping: fast-forward](specs/stepping.md#fast-forward) | M |
| 21 | `claude/pane-commands` | `spyc show`, `spyc hide`, `output`, and a redraw after gdb's own commands that move the process | [stepping: commands](specs/stepping.md#commands), [state-and-render: panes](specs/state-and-render.md#panes) | S |

## M3: explanations for v1

Goal: what the corpus reaches has a checked explanation: about 60 instructions, the 20 most frequent `cdive`
landings, the concepts and the skip entries.

| # | Branch | Task | Specs | Size |
|---|---|---|---|---|
| 22 | `claude/explanations-checks` | `explain.py`, the file schema, the schema, symbol, evidence and review checks, the coverage report, `tools/explanations/inventory.py` and `show.py` | [explanations: file, checks, interface](specs/explanations.md#file) | M |
| 23 | `claude/explanations-style` | The first ten entries, for the maintainer to set the style | [explanations: form, writing and review](specs/explanations.md#form) | M |
| 24 | `claude/explanations-reach` | The corpus, `landings.py`, and the reach check | [explanations: what is covered, checks](specs/explanations.md#what-is-covered) | M |
| 25 | `claude/explanations-batch-N` | Three batches of about 30 entries, each with its two reviews | [explanations: writing and review](specs/explanations.md#writing-and-review) | M each |

## M4: release 0.1.0

| # | Branch | Task | Specs | Size |
|---|---|---|---|---|
| 26 | `claude/readme` | The README in the layout of [style.md](style.md#docs), with the `spyc` shell alias for the Docker image, the limits (Docker only, stdin, threads, only the script file is stepped, deep C recursion at `-O0`, the monitoring tool id, `cd`) and the SPyC to CPython table | [design: release](design.md#release) | M |
| 27 | `claude/release-0.1.0` | `CHANGELOG.md`, started with 0.1.0, the version, then the maintainer tags `v0.1.0` | [design: release](design.md#release) | S |

## v1.1: the rest of the design

Planned in detail after 0.1.0, from the same specs, in this order:

| Branch | Task | Specs |
|---|---|---|
| `claude/cstep` | The C line step, `cstep`, running freely from the `c` level | [stepping: C line steps, cstep](specs/stepping.md#c-line-steps) |
| `claude/pybreak` | `pybreak` (add, remove, list) | [breakpoints: setting and clearing](specs/breakpoints.md#setting-and-clearing-a-breakpoint) |
| `claude/pycontinue` | `pycontinue` at native speed | [breakpoints: pycontinue](specs/breakpoints.md#pycontinue) |
| `claude/break-option` | `spyc run --break LINE` | [stepping: start](specs/stepping.md#start) |
| `claude/wide-layout` | The wide layout | [state-and-render: layout](specs/state-and-render.md#layout) |
| `claude/run-code-option` | `spyc run -c CODE` | [packaging: launcher](specs/packaging.md#launcher) |
| `claude/spyc-check` | `spyc check`, the 11 checks | [packaging: spyc check](specs/packaging.md#spyc-check) |
| `claude/publish` | `publish.yaml` with trusted publishing. The maintainer sets up the PyPI project and the `pypi` environment | [packaging: CI, release](specs/packaging.md#release) |
| `claude/explanations-batch-N` | The remaining entries, and the coverage check as a gate | [explanations](specs/explanations.md) |
| `claude/release-0.2.0` | `CHANGELOG.md` for 0.2.0, the version, then the maintainer tags `v0.2.0` | [design: release](design.md#release) |

## Order and dependencies

- Tasks 1 and 2 come first: every gdb task needs the image to run its integration tests.
- In M1, tasks 3 to 5 can be built in any order; 6 needs 3 and 5; 7 to 9 follow in order.
- M2 needs M1. Within it, 10 to 14 follow the script, 15 to 17 the C level, and 18 to 20 the agent: the spike
  comes before the agent so that its result can shape it.
- M3 needs `cdive` (task 15) for the corpus landings; task 22 can start any time after task 5.
- Totals, at the sizes above: M1 about 28 sessions, M2 about 28, M3 about 15, M4 about 4, so about 75 to 0.1.0,
  where the first plan held about 109 before the bytecode and C levels were done. At one session a day, the first
  `opstep` screen comes after about four weeks, and 0.1.0 after about two and a half months.

## Keeping the design current

A task that finds a spec wrong fixes the spec in the same pull request, before the code. A change to the
architecture, the scope or a decision updates [design.md](design.md) first, as CLAUDE.md requires.
