# 11. Every change through a reviewed PR

Status: accepted.

## Context

Claude does most of the work on SPyC.

## Decision

`main` is protected by convention. Claude works on branches and the maintainer merges.

## Alternatives considered

- **Commits straight to `main`:** not used.

## Consequences

Every change is reviewed before it lands. The workflow is in [CLAUDE.md](../../CLAUDE.md).
