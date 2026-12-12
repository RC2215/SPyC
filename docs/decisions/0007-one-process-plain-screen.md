# 7. One process inside gdb, a plain screen redrawn each step

Status: accepted.

## Context

SPyC needs a user interface and a way to talk to gdb.

## Decision

Run everything in one process inside gdb, and redraw a plain screen at each step. Commands return a `DebuggerState`
and a separate renderer draws it.

## Alternatives considered

- **GDB/MI, a second process, or Textual:** not used.

## Consequences

A full-screen TUI can be added later on the same state. Stepping and drawing are tested on their own.
