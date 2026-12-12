# SPyC Design
> More than Python, less than C.

**SPyC** lets you step through a Python script and, at any line, dive into the CPython C code that runs it.
It is a terminal debugger for CPython 3.15 on Linux, built on gdb.

The `spike` branch proved the core idea. This document describes the production design that replaces it.

## Table of Contents

- [Goals](#goals)
- [User Experience](#user-experience)
- [Architecture](#architecture)
- [Components](#components)
- [Scope for v1](#scope-for-v1)
- [Testing](#testing)
- [Release](#release)
- [Licensing](#licensing)
- [Decisions](#decisions)

## Goals

- **One install:** `pip install rc-spyc` is all the user does. Everything else is fetched on first run.
- **Python first:** The user steps through their own script. C appears only when they ask for it.
- **Real C:** Diving lands on the C function that does the work, not on the eval loop plumbing.
- **Plain gdb underneath:** Every gdb command keeps working, for users who want to go deeper.

## User Experience

```bash
pip install rc-spyc
spyc run examples/add.py
```

The first run downloads the debug CPython build and its gdb helpers into the cache, then opens a split view:
the Python source on one side, the C source on the other, and the mixed Python and C stack below.

| Command | Key | What it does |
|---|---|---|
| `pystep` | `n` | Run to the next line of the script |
| `cdive` | `d` | Step into the next C function the current line calls. Repeat to walk through them |
| `pyreturn` | `r` | Finish the C code and go back to the eval loop |
| `mixed` | `w` | Show the Python and C stack, interleaved |
| `pybreak` | `b` | Stop at a line of the script |
| `continue` | `c` | Run to the next breakpoint |

`spyc run --plain` skips the split view and opens the gdb console with the same commands.

## Architecture

SPyC runs code in three interpreters. The boundaries between them shape the whole package.

The package lives in `rc_spyc/` at the repository root and is imported as `rc_spyc`. It is installed as `rc-spyc` and run as `spyc`.

```
 user's Python (>= 3.10)               gdb's embedded Python             debug CPython 3.15
┌──────────────────────────┐  GDB/MI  ┌──────────────────────────┐ ptrace ┌───────────────────┐
│ cli ─ fetcher            │◄────────►│ rc_spyc.gdb              │◄──────►│ _bootstrap.py     │
│  │                       │  (JSON)  │  commands ─ stepping     │        │  sys.monitoring   │
│ session ─ tui            │          │  frames ─ libpython.py   │        │  user's script    │
└──────────────────────────┘          └──────────────────────────┘        └───────────────────┘
```

- **Host side** (`rc_spyc/`) runs in the user's Python. It fetches the build, starts gdb and shows the UI.
- **gdb side** (`rc_spyc/gdb/`) runs in gdb's embedded Python. It adds the SPyC commands and reads frames.
- **Debuggee side** (`rc_spyc/_bootstrap.py`) runs in the debug CPython. It starts the script with LINE events on.

The host talks to gdb over GDB/MI (`gdb --interpreter=mi3`). The gdb side registers each SPyC command twice:
as a console command for `--plain`, and as an MI command (`-spyc-step`, `-spyc-dive`, ...) that returns
the new state as a structured record. The host never parses console text.

## Components

### CLI

`rc_spyc/cli.py`, built with Click. Entry point `spyc`.

- `spyc run SCRIPT [ARGS]...` starts a session.
- `--python` and `SPYC_PYTHON` use a local debug build instead of the downloaded one.
- `--cpython-src` and `SPYC_CPYTHON_SRC` use a local CPython source tree for C sources and gdb helpers.
- `--plain` opens the gdb console instead of the split view.
- `--commands FILE` (with `--plain`) runs the SPyC commands in the file, prints each result, and exits.
  It makes every session scriptable, for tests and for checking a change without the interactive UI.
- `spyc cache` lists and clears the cache.

Before starting, it checks that gdb is installed and recent enough, and fails with a short message that says how to fix it.

### Debug-build fetcher

`rc_spyc/fetcher.py`. Makes sure the debug CPython, its C sources and `libpython.py` are in the cache.

- The build is CPython 3.15.x configured with `-O0 -g3`. It keeps the release ABI, so regular wheels still install,
  while every C line stays steppable. The archive includes the matching C sources.
- Archives are published by SPyC's own `build-cpython.yaml` workflow to GitHub Releases.
- The expected SHA-256 of every archive is shipped inside the package (`_builds.py`).
  A download that does not match is deleted and reported. Checksums are never read from the download server.
- `libpython.py` is fetched from the `python/cpython` tag of the exact build version.
- Cache root is `$XDG_CACHE_HOME/spyc/<version>/`. Downloads go to a `.part` file and are renamed when complete,
  so an interrupted download never leaves a broken cache.
- Progress is shown while downloading. Network errors name the URL and suggest `--python`.

### Session

`rc_spyc/session.py`. Owns one gdb process.

- Starts gdb with `libpython.py`, the gdb side and the bootstrap, then talks GDB/MI.
- Exposes typed methods (`step()`, `dive()`, `ret()`, `stack()`, `add_breakpoint()`) that return a `DebuggerState`.
- `DebuggerState` is a plain dataclass: current Python location, current C location, mixed stack, program output, exit status.
- Knows nothing about the UI, so it is tested on its own.

### gdb backend

`rc_spyc/gdb/commands.py` and `rc_spyc/gdb/stepping.py`. Loaded by gdb, imports only the stdlib, `gdb` and `libpython.py`.

- **Line stepping:** `_bootstrap.py` turns on `sys.monitoring` LINE events for the target script only.
  Other files get `DISABLE` after their first event. Each new line calls `_Py_call_instrumentation_line()`,
  where a filtered breakpoint stops. `pystep` is one `continue` plus a `finish`.
- **Diving:** `cdive` single-steps in C and stops at the first frame that is not plumbing.
  Plumbing is the eval loop (`ceval.c`, `generated_cases.c.h`, `ceval_macros.h`, `instrumentation.c`)
  and inline helpers under `Include/`. The list lives in one place and is covered by integration tests.
  A step limit guards against runaway dives.
- **Returning:** `pyreturn` finishes frames until the eval loop is back on top.
- **Breakpoints:** `pybreak FILE:LINE` is checked in the line breakpoint's `stop()`, so no extra C breakpoints are needed.
- Errors raise `gdb.GdbError` with a short message.

### Python-frame reader

`rc_spyc/gdb/frames.py`. The only module that knows CPython's internal frame layout.

- Walks gdb frames and, for each `_PyEval_EvalFrameDefault`, lists the Python frames it runs, using `libpython.py`.
- Returns plain records (file, line, function, kind) for the mixed stack.
- When CPython 3.15.x changes an internal structure, this is the module to fix.

### Terminal UI

`rc_spyc/tui/`, built with Textual. Imports `Session` and nothing from the gdb side.

- Python source pane, C source pane, mixed stack pane, program output pane.
- Key bindings for the commands above, and a command line that passes anything else to gdb.
- Tested with Textual's pilot against a fake `Session`.

## Scope for v1

**In:**

- Linux on x86_64, CPython 3.15 (the build SPyC downloads, or a local `-O0 -g3` build).
- `spyc run` of a single script, with arguments.
- `pystep`, `cdive`, `pyreturn`, `mixed`, `pybreak`, `continue`, in the split view and in `--plain`.
- `--commands FILE` for scripted sessions.
- The debug-build fetcher with checksum verification, and `spyc cache`.

**Out:**

- Attaching to a running process.
- Other Python versions, free-threaded builds, subinterpreters, multiple threads.
- macOS, Windows, and Linux on aarch64 (a candidate for v1.1).
- Diving into third-party C extensions beyond what their own debug info allows.
- IDE integration (Debug Adapter Protocol).

## Testing

- **Unit tests** cover the CLI, the fetcher (with a local HTTP server and bad checksums), the session (with a fake gdb MI stream)
  and the TUI (with a fake session). No gdb and no network.
- **Integration tests** (`@pytest.mark.gdb`) run scripts from `tests/scripts/` under real gdb with the debug build,
  and assert where `cdive` lands and what the mixed stack shows. These catch wrong C landings that look right at a glance.
- CI runs pre-commit and unit tests on every PR. A separate `gdb` job installs gdb from apt, fetches the debug build
  with SPyC itself, caches it, and runs the integration tests.

## Release

- Semantic versioning, starting at `0.1.0`. Changes are listed in `CHANGELOG.md`, in the Keep a Changelog format.
- `pypi.yaml` publishes `rc-spyc` to PyPI from a tag, using trusted publishing.
- `build-cpython.yaml` builds the debug CPython archive for a given 3.15.x tag and attaches it to a GitHub Release.
  Its checksum is added to `_builds.py` in a regular PR.

## Licensing

SPyC is MIT. CPython code is under the PSF license and is never committed here:
`libpython.py` and the debug build are downloaded at first run, and the build archive carries CPython's own license.

## Decisions

Settled decisions, newest last. A decision changes only through a change to this section.

### 1. Build on gdb

gdb already reads DWARF, steps C, and ships with CPython's `libpython.py` support.
Writing a debugger from scratch, or building on lldb, would cost far more for the same result on Linux.

### 2. Step Python lines with `sys.monitoring`

The bootstrap turns on LINE events for the target script, and gdb stops on `_Py_call_instrumentation_line()`.
This uses CPython's own public hook, instead of guessing lines from bytecode offsets.

### 3. CPython 3.15 only, Linux only

One CPython version keeps the frame reader small and correct. Other versions and platforms come after v1.

### 4. Download the debug build and `libpython.py`

The user only runs `pip install rc-spyc`. A prebuilt `-O0 -g3` CPython is fetched on first run and verified
against a checksum shipped in the package. This keeps the package small and fully MIT.

### 5. Host talks to gdb over GDB/MI

The UI runs in the user's Python and drives gdb with `--interpreter=mi3` and custom MI commands.
The debugger core stays inside gdb, the UI stays outside it, and each is tested on its own. Requires gdb 13 or newer.

### 6. Click for the CLI, Textual for the terminal UI

Click is mature, typed, and has a test runner. Textual gives a split view with panes, key bindings and a test pilot.

### 7. Package name `rc-spyc`

`spyc` is taken on PyPI. Following the `rc-` prefix of RC2215's packages, the distribution is `rc-spyc`,
the import is `rc_spyc`, and the command is `spyc`.

### 8. Every change through a reviewed PR

`main` is protected by convention. Claude works on branches and RC2215 merges.
