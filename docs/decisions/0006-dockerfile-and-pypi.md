# 6. A Dockerfile the user builds, and a PyPI package

Status: accepted.

## Context

SPyC needs a debug build of CPython, its sources, gdb and SPyC itself, all matching.

## Decision

Ship a Dockerfile that builds the debug CPython, its sources, gdb and SPyC, so one command gets everything right. A
PyPI package serves users with a local build, with `spyc check` to verify it.

## Alternatives considered

- **Hosted images or builds:** none are hosted.

## Consequences

The user builds the image. Since 0012, the PyPI package and `spyc check` are delivered in v1.1.
