# Decisions

Settled decisions, newest last. A decision changes only through a PR that updates this file.

## 1. Build on gdb

gdb already reads DWARF, steps C, and ships with CPython's `libpython.py` support.
Writing a debugger from scratch, or building on lldb, would cost far more for the same result on Linux.

## 2. Step Python lines with `sys.monitoring`

The bootstrap turns on LINE events for the target script, and gdb stops on `_Py_call_instrumentation_line()`.
This uses CPython's own public hook, instead of guessing lines from bytecode offsets.

## 3. CPython 3.15 only, Linux only

One CPython version keeps the frame reader small and correct. Other versions and platforms come after v1.

## 4. Download the debug build and `libpython.py`

The user only runs `pip install rc-spyc`. A prebuilt `-O0 -g3` CPython is fetched on first run and verified
against a checksum shipped in the package. This keeps the package small and fully MIT.

## 5. Host talks to gdb over GDB/MI

The UI runs in the user's Python and drives gdb with `--interpreter=mi3` and custom MI commands.
The debugger core stays inside gdb, the UI stays outside it, and each is tested on its own. Requires gdb 13 or newer.

## 6. Click for the CLI, Textual for the terminal UI

Click matches RC2215's other projects. Textual gives a split view with panes, key bindings and a test pilot.

## 7. Package name `rc-spyc`

`spyc` is taken on PyPI. Following `rc-clique`, the distribution is `rc-spyc`, the import is `rc_spyc`,
and the command is `spyc`.

## 8. Every change through a reviewed PR

`main` is protected by convention. Claude works on branches and RC2215 merges.
