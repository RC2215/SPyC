# SPyC Design
> More than Python, less than C.

**SPyC** lets you step through a Python script and zoom in, level by level, from the Python line to the bytecode
instruction that runs it and down to the CPython C code underneath. It is a terminal learning tool for the latest
CPython, on Linux, built on gdb.

Spikes on the real build (S0 to S8 in [the specs](specs/README.md#spikes)) proved that gdb can step a Python script
and dive into C. This document describes the production design. It is the general design; [the specs](specs/README.md) give the detailed design of each part, with the
measurements it rests on.

## Table of Contents

- [Goals](#goals)
- [Users](#users)
- [User Experience](#user-experience)
- [Architecture](#architecture)
- [Components](#components)
- [Explanations](#explanations)
- [Scope for v1](#scope-for-v1)
- [Testing](#testing)
- [Release](#release)
- [Licensing](#licensing)
- [Open Questions](#open-questions)
- [Decisions](#decisions)

## Goals

- **Learn by watching:** Show how CPython carries out the user's own code, from the Python line to the C that does
  the work, with a short explanation at each step.
- **Real CPython, unchanged:** SPyC watches the interpreter from the outside and never changes what runs.
  Specialization, caches and the eval loop behave exactly as in a normal run. The one exception is a breakpoint:
  the first instruction of a breakpoint line runs in its instrumented form, and the screen says so.
- **Python first:** The user starts at the Python line and zooms in only when they ask for it.
- **One command:** A Dockerfile builds everything SPyC needs. `pip install rc-spyc` is there for users with a local build.
- **Plain gdb underneath:** Every gdb command keeps working, for users who want to go deeper, except `cd`, which
  SPyC replaces.

## Users

Python developers who are curious about what happens beneath their code, students and teachers of CPython internals,
and new CPython contributors. They read Python well and may read little or no C: the explanations carry them through.

SPyC is not a general-purpose C debugger, not a replacement for pdb, and not a tool for debugging C extensions.

## User Experience

```bash
docker build -t spyc https://github.com/rc2215/spyc.git
docker run -it --rm --cap-add=SYS_PTRACE -v "$PWD:/work" spyc run loop.py
```

`--cap-add=SYS_PTRACE` lets gdb trace the script inside the container. The README suggests a shell alias, so that
the image is used like a local command:

```bash
alias spyc='docker run -it --rm --cap-add=SYS_PTRACE -v "$PWD:/work" spyc'
spyc run loop.py
```

### Zoom levels

| Command | Alias | Level | What it does |
|---|---|---|---|
| `pystep` | `pn` | Python line | Run to the next line of the script |
| `pynext` | `po` | Python line | Run to the next line of the current function, stepping over calls |
| `pyfinish` | `pf` | Python line | Run until the current function returns |
| `opstep` | `on` | Bytecode instruction | Run to the next bytecode instruction |
| `cstep` | `cn` | C line | Run to the next line of C, inside or below the current instruction |
| `cdive` | `cd` | C function | Run to the next C function the current instruction calls. Repeat to walk through them |
| `pyreturn` | `cr` | C line | Finish the C functions and return to the instruction's own C code in the eval loop |
| `pybreak` | `pb` | | Stop at a line of the script |
| `pycontinue` | `pc` | Python line | Run to the next breakpoint |

An empty line repeats the last command, so stepping is one key. The short aliases avoid gdb's own `n`, `s`, `c` and `p`;
`cd` replaces gdb's change-directory command, which a session does not need. gdb's own `continue` stays: SPyC resumes
the process with it.

### Screen

Each step clears the terminal and redraws one screen. The panes shown follow the level the user is at:

| Pane | Shows | From level |
|---|---|---|
| Python | The script around the current line | `pystep` |
| Call stack | Python and C frames, interleaved | `pystep` |
| Output | The last lines the script printed. `output` shows all of it | `pystep` |
| Bytecode | The instructions of the current line, the current one marked, with its specialization and explanation | `opstep` |
| C | The C code of the current instruction from `Python/bytecodes.c`, or the C function after `cdive` | `opstep` |
| Value stack | The interpreter's value stack, labeled with the names of the instruction's stack effect | `opstep` |

`spyc show PANE` and `spyc hide PANE` override the default.

- **Layout:** Panes stack vertically. From v1.1, at 160 columns or more, Python and Bytecode sit on the left, C on
  the right, and the stacks and output in a row below.
- **C pane:** The eval loop runs the generated `Python/generated_cases.c.h`. SPyC steps through it and shows the
  matching line of the readable `Python/bytecodes.c`, with the current micro-op marked in the instruction's chain
  (`_GUARD_TOS_INT + _GUARD_NOS_INT + _BINARY_OP_ADD_INT + ...`). A line with no readable match is shown from
  the generated file in a different color. `spyc generated on` always shows the generated file.
- **Value stack:** Top first, each value with its type, a short repr, and the name the instruction's stack effect gives it
  (`(left, right -- res)`). Values the instruction consumes are marked; values it produced are marked as new.
- **Colors:** A fixed color per pane title, a highlighted current line, consumed values in red and new values in green,
  syntax highlighting with Pygments when it is installed, and explanations in a dim line under their pane.
  Colors only on a TTY and never when `NO_COLOR` is set.

### Scripted sessions

`spyc run --commands FILE SCRIPT` runs the commands in the file, prints each screen without clearing,
and exits. It makes every session reproducible, for tests and for checking a change without a terminal.

### Without Docker (v1.1)

`pip install rc-spyc` installs the same tool for users who have their own debug build:
`spyc run --python PATH --cpython-src DIR SCRIPT`. `spyc check` checks every requirement and says how to fix
what is missing: the CPython version and build flags, the C sources, gdb and its Python, the ptrace permission,
hardware watchpoints, and Pygments.

## Architecture

Everything runs in one gdb process. SPyC adds its commands to gdb's own console and draws the screen from there.

```
 launcher (any Python >= 3.10)          gdb's embedded Python                debug CPython
┌──────────────────────────┐  exec  ┌──────────────────────────────┐ ptrace ┌──────────────────┐
│ rc_spyc.cli               │──────►│ rc_spyc.gdb                   │◄──────►│ the user's script │
│  run, check               │       │  commands ─ stepping          │        │ (unmodified)      │
└──────────────────────────┘        │  tracker ─ frames ─ cases     │        └──────────────────┘
                                    │  state ─ render ─ explain     │
                                    └──────────────────────────────┘
```

- **Launcher** (`rc_spyc/cli.py`) runs in any Python. It checks the requirements, then replaces itself with gdb,
  loading CPython's `libpython.py` and the gdb side.
- **gdb side** (`rc_spyc/gdb/`) runs in gdb's embedded Python. It tracks the interpreter, builds the state,
  and draws it.
- **The debugged CPython** runs the user's script directly. Nothing of SPyC is loaded into it, except a few lines
  that report breakpoints, injected at start and idle until the user sets one. They hold one `sys.monitoring` tool
  id ([breakpoints.md](specs/breakpoints.md)).

### State and rendering

Every command returns a `DebuggerState`: a plain dataclass with the Python location, the current instruction and its
micro-op, the C location, the value stack, the call stack, the program output and the exit status. A separate renderer
turns the state into the screen. Commands never print. This keeps the stepping logic testable on its own,
and lets a full-screen TUI be added later by drawing the same state.

### Tracking the interpreter

SPyC does not use `sys.monitoring`: its LINE and INSTRUCTION events replace instructions with instrumented ones
that run the generic, unspecialized form, so the user would never see `FOR_ITER_RANGE` or `BINARY_OP_ADD_INT`.

At the start of every instruction the eval loop writes `frame->instr_ptr`. SPyC puts a hardware access watchpoint on
that field of the current frame and keeps only the stops on the line right after that write, so gdb stops once per
instruction, in that frame only. Measured on 3.15.3 with an `-O0 -g3` build: 0.45 to 0.71 ms per instruction, and
specialization happens live (`FOR_ITER` turns into `FOR_ITER_RANGE` on the third pass of a loop).

- `opstep` continues to the next instruction stop.
- `pystep` repeats it until the line, computed from `instr_ptr` and the code's line table, changes. A line that runs
  many instructions, such as a comprehension, is finished at native speed instead.
- Calls and returns are followed by a second hardware watchpoint, on `tstate->current_frame`, with a condition gdb
  evaluates itself: it stops only when the new frame's code belongs to the script, or when the watched frame is left.
  The instruction watchpoint then moves to that frame. Code outside the script runs with no stop, apart from 0.2 to
  0.33 ms per Python frame change.
- When the watched frame returns into library code, the instruction watchpoint is removed before its memory is
  reused. Details in [tracker.md](specs/tracker.md).

A hardware watchpoint uses the CPU's debug registers through the kernel, for the traced process only.
Some virtual machines and emulators do not provide them: `spyc check` reports it.

## Components

### Launcher

`rc_spyc/cli.py`, built with argparse. Entry point `spyc`.

- `spyc run SCRIPT [ARGS]...` starts a session; from v1.1, `spyc run -c CODE [ARGS]...` runs code given on the
  command line, as `python -c` does.
- `--python` and `SPYC_PYTHON` select the debug CPython. The Docker image sets them.
- `--cpython-src` and `SPYC_CPYTHON_SRC` select the matching CPython source tree.
- `--commands FILE` runs a scripted session.
- `--break LINE` (repeatable, v1.1) sets breakpoints before the first screen and runs to the first one reached.
- `spyc check` (v1.1) checks the requirements and prints one line per check, with a fix for each failure.

### Docker image

`Dockerfile` at the repository root, built by the user.

- Base `ubuntu:24.04`, for gdb 15, Python 3.12 inside gdb and `python3-pygments`.
- CPython at the exact supported tag, configured with `-O0 -g3` and built with gcc, so the eval loop uses computed
  gotos and every C line is steppable. The JIT stays off.
- The C sources stay in the image, for gdb, for the C pane and for the explanation checks.
- SPyC is installed from the build context, so the image matches the commit it was built from.
- The bytecode metadata (see [Cases](#cases)) is generated during the build.
- Runs as a non-root user, with `/work` as the working directory and `spyc` as the entry point.

### Tracker

`rc_spyc/gdb/tracker.py`. Owns the watchpoints and knows which frame is current, as described in
[Tracking the interpreter](#tracking-the-interpreter).

### Stepping

`rc_spyc/gdb/stepping.py`. The commands of the zoom levels, built on the tracker.

- `pynext` and `pyfinish` narrow the frame watchpoint to the current frame and its caller, so calls run without
  stops.
- `cstep` moves one C line, inside the current instruction or below it. It steps by machine instructions,
  because gdb's own `step` can run away in functions that start with a label (`_Py_dict_lookup`).
- `cdive` lands on the C function a `CALL` calls, found from the callable on the value stack. For other instructions
  it steps until a new C frame appears below the eval loop, and lands there.
  It steps over helpers that are plumbing, such as `check_periodics`. When the call is to a Python function of the script it
  lands on that function's first instruction instead; a Python function from elsewhere has no C function to show. It lands in the specializer (`_Py_Specialize_*`), because watching
  specialization is part of what SPyC teaches. The plumbing list lives in one place and is covered by integration tests.
  Measured: 0.01 to 0.25 s per dive. Details in [stepping.md](specs/stepping.md).
- `pyreturn` finishes C frames until the eval loop is back on top.
- Errors raise `gdb.GdbError` with a short message.

### Frames

`rc_spyc/gdb/frames.py`. Reads the interpreter's internal structures, using `libpython.py` where it can.

- The Python location from `instr_ptr` and the code's line table.
- The value stack, from the eval loop's `stack_pointer` (or the frame's saved `stackpointer` away from an
  instruction start) down to the frame's stack base, with each `_PyStackRef` decoded: tagged ints, immortal and
  borrowed references, and NULL.
- The mixed call stack: gdb frames, with the Python frames of the `tstate->current_frame` chain placed under the
  eval loop frame that runs them.

This module and the generated metadata are the only places that know a CPython version's internals.

### Cases

`rc_spyc/gdb/cases.py`. Maps the eval loop's code to the bytecode definitions.

- A metadata file is generated from `Python/bytecodes.c` and `Python/generated_cases.c.h` of the exact build:
  opcode names (base and specialized), each instruction's chain of micro-ops, each micro-op's stack effect,
  and the line ranges of each micro-op in both files.
- At run time it answers: which instruction and micro-op a line of `generated_cases.c.h` belongs to,
  and which line of `bytecodes.c` it matches.
- The file is generated in the Docker build, or on first run into the cache for a pip install. It is derived from
  CPython's source, so it is never committed or shipped in the package.

### Renderer

`rc_spyc/gdb/render.py`. Turns a `DebuggerState` into the screen, as described in [Screen](#screen).
Plain functions of the state and the terminal size, with no gdb calls, so it is tested without gdb.

## Explanations

Short English explanations, written ahead of time and shipped in `rc_spyc/gdb/explanations.json`. No AI at run time.

- **What is covered:** every base and specialized opcode, the micro-ops that are not obvious from their instruction,
  the C macros and helpers that recur in `bytecodes.c`, the five concepts the value stack shows (tagged ints,
  immortal and borrowed references, `NULL`, new values), and the C functions `cdive` lands on most,
  measured over a corpus of examples. About 300 entries for 3.15, about 90 of them in v1.
- **Form:** at most two lines, saying what it does and why it is interesting, never repeating the name.
  Free-threaded-only code, `assert` and statistics share one "safe to skip" entry, and the code generator's own
  lines (`DEAD(...)`) another.
- **Each entry carries:** the symbol it explains, a fingerprint of each source line its claims rest on
  (a hash, so no CPython text is committed), and a short Python snippet that makes it appear.
- **Checks:** a test verifies that each symbol exists and each fingerprint matches a line inside the symbol's own
  definition in the source of the exact build. An integration test runs each snippet and verifies that the symbol is reached.
  Two independent reviews check each entry against the source; an entry is kept only when both agree,
  and an entry that fails twice is dropped and the code is shown alone. See [explanations.md](specs/explanations.md).
- The maintainer reviews the first ten entries to set the style. The tool says that the explanations were written with AI and
  checked against the source, and links to issue reporting.

## Scope for v1

v1 is a walking skeleton: the smallest SPyC that shows what pdb cannot, the bytecode and the C beneath a line, built
end to end first and widened afterwards. The bytecode and C levels come first, by about the 28th session, so they
are tried on real scripts early. See [the roadmap](roadmap.md).

**In v1 (release 0.1.0):**

- Linux on x86_64, in the Docker image only. The latest stable CPython only: 3.15.3 today.
- `spyc run` of a single script with arguments, and `--commands`.
- `pystep`, `pynext`, `pyfinish`, `opstep`, `cdive` and `pyreturn`, with the narrow screen described above.
- The explanations of what the corpus reaches (about 60 instructions, the 20 most frequent `cdive` landings, the
  concepts and the skip entries), with their checks. The coverage check is a report, not a gate.
- The Dockerfile.

**In v1.1 (release 0.2.0):** the rest of the design, each part already specified.

- `cstep`.
- `pybreak`, `pycontinue` and `spyc run --break LINE`.
- The wide layout.
- `spyc run -c CODE`.
- `spyc check` and the PyPI package.
- The explanations of every instruction, with the coverage check as a gate.

**Out:**

- A full-screen TUI (Textual or gdb's own TUI). The state and renderer split keeps the door open.
- Other CPython versions, and a reduced mode without the bytecode level.
- macOS, Windows, Linux on aarch64, and Docker Desktop on macOS or Windows.
- Attaching to a running process, threads, subinterpreters, free-threaded builds.
- Reading from stdin (`input()`).
- Stepping through the user's other modules: only the script file is stepped, and a module next to it runs without
  stops.
- Deep C recursion as in an optimized build: CPython is built with `-O0`, so C frames are larger, and recursion through
  C (`sorted` calling `__lt__` calling `sorted`) overflows the 8 MB C stack at a depth of 200 to 400.
- C extensions beyond what their own debug info allows.
- AI explanations at run time.

## Testing

- **Unit tests** cover the launcher, the renderer (with recorded states), the cases mapping (with a small metadata
  fixture of SPyC's own), and the explanations data. No gdb, no CPython source and no network.
- **Integration tests** (`@pytest.mark.gdb`) run scripts from `tests/scripts/` under real gdb, inside the Docker image,
  and assert the instruction sequence (including specialization), the value stack, where `cdive` lands,
  and that each explanation's snippet reaches its symbol.
- CI runs pre-commit and the unit tests, on Python 3.10 to 3.15, on every PR. A separate job builds the image, caches it, and runs the
  integration tests in it.

## Release

- Semantic versioning, starting at `0.1.0`. Changes are listed in `CHANGELOG.md`, in the Keep a Changelog format.
- **One CPython per major version:** each major version of SPyC supports one CPython minor version, the latest stable
  one. When a new CPython minor version is released, SPyC moves to it in a new major version.
  Earlier releases stay available by tag (`docker build https://github.com/rc2215/spyc.git#v1.4.0`).
  The README lists which SPyC version matches which CPython version. There is no maintenance branch.
- CPython patch releases are picked up within the same major version.
- From v1.1, `publish.yaml` publishes `rc-spyc` to PyPI from a tag, using trusted publishing.

## Licensing

SPyC is MIT. CPython code is under the PSF license and is never committed here or shipped in the package:
the Docker image builds CPython from its own source, and the bytecode metadata is generated from that source on the
user's machine.

## Open Questions

The questions the general design left open are settled in the specs, each with a spike on the real build:

- **`pycontinue` and `pybreak` on long runs:** local `sys.monitoring` LINE events on the code objects that hold a
  breakpoint, set from gdb, with `DISABLE` everywhere else. 1,000,000 loop iterations to a breakpoint in 0.28 s.
  See [breakpoints.md](specs/breakpoints.md).
- **Following calls:** a second watchpoint on `tstate->current_frame` with a condition evaluated by gdb, 0.2 to
  0.33 ms per frame change. Generators, callbacks from C, imports and exceptions are covered in
  [tracker.md](specs/tracker.md).
- **The cases metadata:** CPython's own `Tools/cases_generator`, run by the target interpreter and cached.
  See [cases.md](specs/cases.md).
- **The opcode table inside gdb:** from that metadata, including the target's `dis` tables.

## Decisions

Settled decisions, newest last. A decision changes only through a change to this section.

### 1. Build on gdb

gdb already reads DWARF, steps C, and ships with CPython's `libpython.py` support.
Writing a debugger from scratch, or building on lldb, would cost far more for the same result on Linux.

### 2. A learning tool for curious Python developers

Every choice favors showing and explaining how CPython works over debugging power.

### 3. Track instructions with a hardware watchpoint, not `sys.monitoring`

`sys.monitoring` replaces instructions with instrumented ones that run the generic form, which hides specialization:
measured on 3.15.3, a loop under LINE events never shows `FOR_ITER_RANGE`. A watchpoint on `frame->instr_ptr` changes
nothing in the interpreter and costs about 0.45 ms per instruction.

### 4. Four zoom levels

`pystep`, `opstep`, `cstep` and `cdive`. The bytecode level and the eval loop are where most of the interesting work
happens, so they are first-class levels, not plumbing to skip.

### 5. The latest CPython only, one per major version, Linux x86_64 only

SPyC reads interpreter internals that change between minor versions, so supporting several at once multiplies the
work. Each major version of SPyC targets one CPython minor version; earlier versions stay available by tag.
A reduced, version-independent mode was considered and rejected: without the bytecode level it loses most of the
teaching value.

### 6. A Dockerfile the user builds, and a PyPI package

The Dockerfile builds the debug CPython, its sources, gdb and SPyC, so one command gets everything right.
No images or builds are hosted. The PyPI package serves users with a local build, with `spyc check` to verify it.

### 7. One process inside gdb, a plain screen redrawn each step

No GDB/MI, no second process, no Textual. Commands return a `DebuggerState` and a separate renderer draws it,
so a full-screen TUI can be added later on the same state.

### 8. argparse for the launcher

The launcher has two commands and a few options. The stdlib is enough, and gdb's side needs no dependencies.
Pygments is optional, used only when gdb's Python has it.

### 9. Explanations written ahead of time and checked automatically

About 300 English entries, each tied to fingerprinted source lines and a snippet that reaches it, checked by tests and two
independent reviews. No AI at run time: answers must be correct, the same for everyone, and work offline.

### 10. Package name `rc-spyc`

`spyc` is taken on PyPI. Following the `rc-` prefix of the maintainer's packages, the distribution is `rc-spyc`,
the import is `rc_spyc`, and the command is `spyc`.

### 11. Every change through a reviewed PR

`main` is protected by convention. Claude works on branches and the maintainer merges.

### 12. v1 is a walking skeleton; v1.1 completes the design

Found in the second review: built in the first order, the bytecode and C levels came only after about 38 sessions,
and the plan held about 109. v1 ships the levels that pdb lacks first, in Docker only; `cstep`, breakpoints, the
PyPI package with `spyc check`, and full explanation coverage follow in v1.1. Decisions 4, 6 and 9 still hold: they
are delivered across the two releases.
