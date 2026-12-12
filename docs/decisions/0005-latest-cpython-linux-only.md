# 5. The latest CPython only, one per major version, Linux x86_64 only

Status: accepted.

## Context

SPyC reads interpreter internals that change between CPython minor versions.

## Decision

Support the latest CPython only, on Linux x86_64. Each major version of SPyC targets one CPython minor version;
earlier versions stay available by tag.

## Alternatives considered

- **Several CPython versions at once:** multiplies the work.
- **A reduced, version-independent mode:** without the bytecode level it loses most of the teaching value.

## Consequences

A new CPython minor version means a new major version of SPyC. Users of an older CPython use an older tag.
