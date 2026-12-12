# 9. Explanations written ahead of time and checked automatically

Status: accepted.

## Context

Each step shows a short explanation, and the explanations must be right.

## Decision

About 300 English entries, written ahead of time, each tied to fingerprinted source lines and a snippet that reaches
it, checked by tests and two independent reviews.

## Alternatives considered

- **AI at run time:** answers must be correct, the same for everyone, and work offline.

## Consequences

The explanations are data in the package, checked in CI. Since 0012, v1 ships the entries the corpus reaches and
v1.1 the rest.
