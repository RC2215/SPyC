# 8. argparse for the launcher

Status: accepted.

## Context

The launcher has two commands and a few options.

## Decision

Use argparse. The stdlib is enough, and gdb's side needs no dependencies. Pygments is optional, used only when gdb's
Python has it.

## Alternatives considered

- **A command-line library:** a dependency that the launcher does not need.

## Consequences

The package has no runtime dependencies.
