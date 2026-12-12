# 2. A learning tool for curious Python developers

Status: accepted.

## Context

A tool that mixes Python and C stepping could aim at learners or at people debugging their programs.

## Decision

SPyC is a learning tool for curious Python developers. Every choice favors showing and explaining how CPython works
over debugging power.

## Alternatives considered

- **A general-purpose C debugger, a replacement for pdb, or a tool for debugging C extensions:** each would trade
  the explanations and the zoom levels for debugging features.

## Consequences

Features are judged by what they teach, and the explanations are part of the product.
