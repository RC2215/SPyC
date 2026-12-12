# 12. v1 is a walking skeleton; v1.1 completes the design

Status: accepted.

## Context

Found in the second review: built in the first order, the bytecode and C levels came only after about 38 sessions,
and the plan held about 109.

## Decision

v1 ships the levels that pdb lacks first, in Docker only; `cstep`, breakpoints, the PyPI package with `spyc check`,
and full explanation coverage follow in v1.1.

## Alternatives considered

- **The first order, the whole design in v1:** the core value would come last.

## Consequences

Decisions 0004, 0006 and 0009 still hold: they are delivered across the two releases. See the
[roadmap](../roadmap.md).
