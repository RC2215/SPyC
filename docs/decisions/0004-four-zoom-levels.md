# 4. Four zoom levels

Status: accepted.

## Context

The user moves from a Python line to the C that runs it, and needs a way to stop at each layer in between.

## Decision

Four zoom levels: `pystep`, `opstep`, `cstep` and `cdive`. The bytecode level and the eval loop are first-class
levels.

## Alternatives considered

- **Python and C only, skipping the bytecode level and the eval loop as plumbing:** that is where most of the
  interesting work happens.

## Consequences

Each level has its own command, panes and explanations. Since 0012, `cstep` is delivered in v1.1.
