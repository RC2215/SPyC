# 1. Build on gdb

Status: accepted.

## Context

SPyC has to stop a running CPython, step its C code and read its memory. It needs a debugger underneath.

## Decision

Build on gdb. gdb already reads DWARF, steps C, and ships with CPython's `libpython.py` support.

## Alternatives considered

- **A debugger written from scratch:** would cost far more for the same result on Linux.
- **lldb:** would cost far more for the same result on Linux, and has no `libpython.py`.

## Consequences

SPyC runs inside gdb's embedded Python and is bound to gdb's Python API. Linux is the only platform (see 0005).
